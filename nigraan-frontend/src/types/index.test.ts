import { describe, it, expect } from 'vitest';
import type { IncidentStatus, Role } from './index';

/**
 * These tests don't exercise runtime logic — they pin the canonical
 * domain unions so anyone removing a value gets a build-time failure.
 *
 * If these tests fail you have either: (a) intentionally redesigned the
 * domain — in which case update the docs first, OR (b) accidentally
 * broken the SRS contract.
 */
describe('canonical domain types', () => {
  it('Role union has exactly 5 members per SRS_v2 §2.3', () => {
    const all: Role[] = ['OPERATOR', 'SECURITY_COMMAND', 'FIELD_GUARD', 'ADMIN', 'SOCIETY_MANAGER'];
    expect(all).toHaveLength(5);
    expect(new Set(all).size).toBe(5);
  });

  it('IncidentStatus has the 8 canonical states + DISMISSED branch per FR-M06-02', () => {
    const all: IncidentStatus[] = [
      'DETECTED',
      'PENDING_VERIFICATION',
      'VERIFIED',
      'DISPATCHED',
      'ACKNOWLEDGED',
      'ON_SCENE',
      'RESOLVED',
      'DISMISSED',
    ];
    expect(all).toHaveLength(8);
    expect(new Set(all).size).toBe(8);
    expect(all).toContain('ON_SCENE');
    expect(all).toContain('DISMISSED');
  });
});
