import { describe, expect, it } from 'vitest';
import { formatLength, namesFromLines } from './format';

describe('formatLength', () => {
  it('shows minutes and seconds to a tenth', () => {
    expect(formatLength(4.7)).toBe('0:04.7');
    expect(formatLength(62.5)).toBe('1:02.5');
    expect(formatLength(600)).toBe('10:00.0');
  });
});

describe('namesFromLines', () => {
  it('drops blank lines and trims', () => {
    expect(namesFromLines(' Luna \n\nGalaxie 500\n')).toEqual(['Luna', 'Galaxie 500']);
  });
});
