import { describe, expect, it } from 'vitest';
import { callerPhone, isCompatible, parseAgentMessage } from './protocol';

describe('agent protocol', () => {
  it('accepts agents with the same major version only', () => {
    expect(isCompatible('1.0')).toBe(true);
    expect(isCompatible('1.7')).toBe(true);
    expect(isCompatible('2.0')).toBe(false);
    expect(isCompatible('')).toBe(false);
  });

  it('ignores messages it does not know', () => {
    expect(parseAgentMessage('not json')).toBeNull();
    expect(parseAgentMessage('{"type":"something-new"}')).toBeNull();
    expect(parseAgentMessage('{"type":"call"}')).toBeNull();
    expect(parseAgentMessage('{"type":"hello","protocol":"1.0","calls":[],"extra":1}')).toMatchObject({
      type: 'hello',
    });
  });

  it('gives a fillable 10-digit number only for known US numbers', () => {
    expect(callerPhone({ number: '4155555555', number_status: 'known' })).toBe('4155555555');
    expect(callerPhone({ number: '14155555555', number_status: 'known' })).toBe('4155555555');
    expect(callerPhone({ number: '5555', number_status: 'known' })).toBeNull();
    expect(callerPhone({ number: '', number_status: 'private' })).toBeNull();
  });
});
