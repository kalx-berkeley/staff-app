/**
 * Who can do a task. Each guide page lists its roles in its front matter
 * (`roles: [...]`), which become badges under the page title and decide which
 * "Start here" pages list it.
 */
export const ROLES = {
  everyone: 'Everyone signed in',
  staff: 'Active and 🆕 staff',
  'active-staff': 'Active staff',
  promotions: 'Promotions',
  publicity: 'Publicity',
  'show-members': 'Specialty Music Show and Talk & Info Show members',
  djs: 'DJs in the studio',
  'station-office': 'Station office',
  'department-heads': 'Department heads',
  'promotions-admins': 'Promotions admins',
  'site-admins': 'Site admins',
} as const;

export type Role = keyof typeof ROLES;

export const ROLE_IDS = Object.keys(ROLES) as [Role, ...Role[]];

/**
 * The "Start here" pages: each lists the tasks of the roles it names, plus
 * every page for everyone.
 */
export const START_HERE: Record<string, { title: string; roles: Role[] }> = {
  staff: { title: 'Staff', roles: ['staff', 'active-staff', 'publicity', 'show-members'] },
  promotions: { title: 'Promotions', roles: ['promotions'] },
  djs: { title: 'DJs', roles: ['djs', 'show-members'] },
  'station-office': { title: 'Station office', roles: ['station-office'] },
  admins: {
    title: 'Admins',
    roles: ['site-admins', 'promotions-admins', 'department-heads'],
  },
};
