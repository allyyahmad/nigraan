import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import type { Role } from '../types';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Role → default landing route. Matches WORKFLOW_v2 §A1. */
export const HOME_ROUTE_BY_ROLE: Record<Role, string> = {
  OPERATOR: '/operator',
  SECURITY_COMMAND: '/command',
  FIELD_GUARD: '/login', // guards use the mobile app, not the web — bounce back
  ADMIN: '/admin',
  SOCIETY_MANAGER: '/analytics',
};
