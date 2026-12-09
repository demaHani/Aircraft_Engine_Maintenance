// Role names and descriptions shown in the interface. The role values ('engineer', 'supervisor', 'admin') come from the backend.
// This file only decides how they are displayed.

// Imports the Role type (the three role words); the leading .. goes up from lib/ to src/.
import type { Role } from '../types';

// How each role is named, shared by every screen that shows or assigns a role.
export const ROLE_LABELS: Record<Role, string> = {
  // The engineer role is shown as "Maintenance Engineer".
  engineer: 'Maintenance Engineer',
  // The supervisor role is shown as "Maintenance Supervisor".
  supervisor: 'Maintenance Supervisor',
  // The admin role is shown as "System Administrator".
  admin: 'System Administrator',
};

// The list of all roles, in the order of the labels above.
export const ROLES = Object.keys(ROLE_LABELS) as Role[];

// What each role may do, shown where an administrator assigns a role. The server enforces these permissions
// (require_roles in backend/app/api); keep the wording in step with them.
export const ROLE_DUTIES: Record<Role, string> = {
  // What engineers may do.
  engineer: 'Investigates engines, re-runs single-engine analyses and records maintenance actions.',
  // What supervisors may do.
  supervisor: 'Uploads sensor-data batches, oversees the fleet and maintenance activity, and re-runs fleet analysis.',
  // What administrators may do.
  admin: 'Manages accounts, alert rules and platform status; reviews fleet data and batches read-only.',
};
