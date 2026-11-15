/**
 * Who may open an admin page (`meta.admin`): "panel" for the pages of the
 * whole panel (its dashboard: anyone the admin menu shows to), otherwise the
 * section's capability (null = admins only, as `admin_only`).
 */
export type AdminAccess = "panel" | { permission: string | null };
