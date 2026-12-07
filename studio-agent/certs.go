package main

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/pem"
	"errors"
	"fmt"
	"log/slog"
	"math/big"
	"net"
	"os"
	"path/filepath"
	"sync/atomic"
	"time"
)

const (
	caCertFile   = "ca.pem"
	caKeyFile    = "ca-key.pem"
	leafCertFile = "localhost.pem"
	leafKeyFile  = "localhost-key.pem"

	caValidity = 10 * 365 * 24 * time.Hour
	// macOS rejects TLS server certs valid for more than 825 days, even from
	// a CA the user trusts.
	leafValidity = 800 * 24 * time.Hour
	// The agent replaces its cert this long before it expires.
	leafRenewBefore = 30 * 24 * time.Hour
)

// localCA is the CA the agent issues its localhost cert from. Its key stays
// in the data folder, readable only by the user.
type localCA struct {
	cert *x509.Certificate
	key  *ecdsa.PrivateKey
}

// loadOrCreateCA reads the CA from dir, creating it when there isn't one.
// created says whether it's new, and so not trusted in the keychain yet.
func loadOrCreateCA(dir string, now time.Time) (ca *localCA, created bool, err error) {
	ca, err = loadCA(dir)
	if err == nil {
		return ca, false, nil
	}
	if !errors.Is(err, os.ErrNotExist) {
		return nil, false, err
	}
	ca, err = createCA(dir, now)
	return ca, err == nil, err
}

func loadCA(dir string) (*localCA, error) {
	cert, err := readCert(filepath.Join(dir, caCertFile))
	if err != nil {
		return nil, err
	}
	key, err := readKey(filepath.Join(dir, caKeyFile))
	if err != nil {
		return nil, err
	}
	return &localCA{cert: cert, key: key}, nil
}

func createCA(dir string, now time.Time) (*localCA, error) {
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return nil, err
	}
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return nil, err
	}
	host, _ := os.Hostname()
	tmpl := &x509.Certificate{
		SerialNumber: randomSerial(),
		Subject: pkix.Name{
			Organization: []string{"KALX"},
			CommonName:   fmt.Sprintf("KALX Studio Agent local CA (%s)", host),
		},
		NotBefore:             now.Add(-time.Hour),
		NotAfter:              now.Add(caValidity),
		KeyUsage:              x509.KeyUsageCertSign | x509.KeyUsageCRLSign,
		BasicConstraintsValid: true,
		IsCA:                  true,
		MaxPathLenZero:        true,
	}
	der, err := x509.CreateCertificate(rand.Reader, tmpl, tmpl, &key.PublicKey, key)
	if err != nil {
		return nil, err
	}
	cert, err := x509.ParseCertificate(der)
	if err != nil {
		return nil, err
	}
	// The key first, so a CA cert on disk always has its key
	if err := writeKey(filepath.Join(dir, caKeyFile), key); err != nil {
		return nil, err
	}
	if err := writePEM(filepath.Join(dir, caCertFile), "CERTIFICATE", der, 0o644); err != nil {
		return nil, err
	}
	return &localCA{cert: cert, key: key}, nil
}

// loadOrIssueLeaf returns the localhost cert, issuing a new one when there
// isn't one, it wasn't issued by ca, or it expires within leafRenewBefore.
func loadOrIssueLeaf(dir string, ca *localCA, now time.Time) (*tls.Certificate, error) {
	certPath := filepath.Join(dir, leafCertFile)
	keyPath := filepath.Join(dir, leafKeyFile)
	if pair, err := tls.LoadX509KeyPair(certPath, keyPath); err == nil {
		leaf, err := x509.ParseCertificate(pair.Certificate[0])
		if err == nil && leaf.CheckSignatureFrom(ca.cert) == nil &&
			leaf.NotAfter.Sub(now) > leafRenewBefore {
			pair.Leaf = leaf
			return &pair, nil
		}
	}
	return issueLeaf(dir, ca, now)
}

func issueLeaf(dir string, ca *localCA, now time.Time) (*tls.Certificate, error) {
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return nil, err
	}
	tmpl := &x509.Certificate{
		SerialNumber: randomSerial(),
		Subject:      pkix.Name{Organization: []string{"KALX"}, CommonName: "localhost"},
		NotBefore:    now.Add(-time.Hour),
		NotAfter:     now.Add(leafValidity),
		KeyUsage:     x509.KeyUsageDigitalSignature,
		ExtKeyUsage:  []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},
		DNSNames:     []string{"localhost"},
		IPAddresses:  []net.IP{net.IPv4(127, 0, 0, 1), net.IPv6loopback},
	}
	der, err := x509.CreateCertificate(rand.Reader, tmpl, ca.cert, &key.PublicKey, ca.key)
	if err != nil {
		return nil, err
	}
	if err := writeKey(filepath.Join(dir, leafKeyFile), key); err != nil {
		return nil, err
	}
	if err := writePEM(filepath.Join(dir, leafCertFile), "CERTIFICATE", der, 0o644); err != nil {
		return nil, err
	}
	leaf, err := x509.ParseCertificate(der)
	if err != nil {
		return nil, err
	}
	return &tls.Certificate{Certificate: [][]byte{der}, PrivateKey: key, Leaf: leaf}, nil
}

// certSource serves the current localhost cert and renews it in place, so
// the agent never needs restarting for a new cert.
type certSource struct {
	dir     string
	ca      *localCA
	current atomic.Pointer[tls.Certificate]
}

func newCertSource(dir string, ca *localCA, now time.Time) (*certSource, error) {
	s := &certSource{dir: dir, ca: ca}
	if err := s.refresh(now); err != nil {
		return nil, err
	}
	return s, nil
}

func (s *certSource) refresh(now time.Time) error {
	cert, err := loadOrIssueLeaf(s.dir, s.ca, now)
	if err != nil {
		return err
	}
	if old := s.current.Load(); old == nil || old.Leaf.SerialNumber.Cmp(cert.Leaf.SerialNumber) != 0 {
		slog.Info("serving localhost cert", "expires", cert.Leaf.NotAfter.Format(time.DateOnly))
	}
	s.current.Store(cert)
	return nil
}

func (s *certSource) getCertificate(*tls.ClientHelloInfo) (*tls.Certificate, error) {
	return s.current.Load(), nil
}

// renewLoop checks the cert twice a day until stop is closed.
func (s *certSource) renewLoop(stop <-chan struct{}) {
	ticker := time.NewTicker(12 * time.Hour)
	defer ticker.Stop()
	for {
		select {
		case <-stop:
			return
		case now := <-ticker.C:
			if err := s.refresh(now); err != nil {
				slog.Error("renewing the localhost cert", "error", err)
			}
		}
	}
}

func randomSerial() *big.Int {
	n, err := rand.Int(rand.Reader, new(big.Int).Lsh(big.NewInt(1), 127))
	if err != nil {
		panic(err)
	}
	return n
}

func readCert(path string) (*x509.Certificate, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	block, _ := pem.Decode(data)
	if block == nil || block.Type != "CERTIFICATE" {
		return nil, fmt.Errorf("%s: no certificate", path)
	}
	return x509.ParseCertificate(block.Bytes)
}

func readKey(path string) (*ecdsa.PrivateKey, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	block, _ := pem.Decode(data)
	if block == nil {
		return nil, fmt.Errorf("%s: no key", path)
	}
	return x509.ParseECPrivateKey(block.Bytes)
}

func writeKey(path string, key *ecdsa.PrivateKey) error {
	der, err := x509.MarshalECPrivateKey(key)
	if err != nil {
		return err
	}
	return writePEM(path, "EC PRIVATE KEY", der, 0o600)
}

func writePEM(path, blockType string, der []byte, mode os.FileMode) error {
	tmp := path + ".tmp"
	data := pem.EncodeToMemory(&pem.Block{Type: blockType, Bytes: der})
	if err := os.WriteFile(tmp, data, mode); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}
