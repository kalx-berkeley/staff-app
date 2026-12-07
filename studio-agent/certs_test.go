package main

import (
	"crypto/x509"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestCAAndLeaf(t *testing.T) {
	dir := t.TempDir()
	now := time.Now()

	ca, created, err := loadOrCreateCA(dir, now)
	if err != nil || !created {
		t.Fatalf("creating the CA: created=%v err=%v", created, err)
	}
	if info, err := os.Stat(filepath.Join(dir, caKeyFile)); err != nil || info.Mode().Perm() != 0o600 {
		t.Fatalf("CA key must be readable only by the user: %v %v", info.Mode(), err)
	}
	again, created, err := loadOrCreateCA(dir, now)
	if err != nil || created || !again.cert.Equal(ca.cert) {
		t.Fatal("a second run must keep the CA (no second keychain prompt)")
	}

	leaf, err := loadOrIssueLeaf(dir, ca, now)
	if err != nil {
		t.Fatal(err)
	}
	roots := x509.NewCertPool()
	roots.AddCert(ca.cert)
	for _, host := range []string{"localhost", "127.0.0.1", "::1"} {
		if _, err := leaf.Leaf.Verify(x509.VerifyOptions{
			DNSName: host, Roots: roots, CurrentTime: now,
			KeyUsages: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},
		}); err != nil {
			t.Errorf("cert doesn't verify for %s: %v", host, err)
		}
	}
	if days := leaf.Leaf.NotAfter.Sub(leaf.Leaf.NotBefore).Hours() / 24; days > 825 {
		t.Errorf("valid %.0f days; macOS rejects more than 825", days)
	}

	// Reused until 30 days before it expires, then replaced
	same, _ := loadOrIssueLeaf(dir, ca, now.Add(700*24*time.Hour))
	if same.Leaf.SerialNumber.Cmp(leaf.Leaf.SerialNumber) != 0 {
		t.Error("replaced the cert too early")
	}
	renewed, _ := loadOrIssueLeaf(dir, ca, now.Add(775*24*time.Hour))
	if renewed.Leaf.SerialNumber.Cmp(leaf.Leaf.SerialNumber) == 0 {
		t.Error("didn't replace a cert expiring within 30 days")
	}
}

func TestLeafFromAnotherCAIsReplaced(t *testing.T) {
	dir := t.TempDir()
	now := time.Now()
	oldCA, err := createCA(t.TempDir(), now)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := issueLeaf(dir, oldCA, now); err != nil {
		t.Fatal(err)
	}
	ca, _, _ := loadOrCreateCA(dir, now)
	leaf, err := loadOrIssueLeaf(dir, ca, now)
	if err != nil || leaf.Leaf.CheckSignatureFrom(ca.cert) != nil {
		t.Fatal("kept a cert the current CA didn't issue")
	}
}
