// Only server-verified app_metadata may grant access.
export function salesScope(user, requestedManager) {
  const access = user?.app_metadata?.sales_access;
  if (!access || typeof access !== "object" || access.enabled !== true) return null;
  if (access.role === "admin") return { managerId: requestedManager || null, admin: true };
  if (access.role !== "manager" || typeof access.manager_id !== "string" ||
      !access.manager_id.trim() || access.manager_id.length > 128) return null;
  if (requestedManager && requestedManager !== access.manager_id) return null;
  return { managerId: access.manager_id, admin: false };
}

// The legacy dashboard RPC includes global dictionaries and source counts.
// Remove them until a scoped SQL contract is available.
export function scopeDashboard(data, scope) {
  if (scope.admin || !data || typeof data !== "object") return data;
  const { source_event_count, filter_options, ...safe } = data;
  return { ...safe, source_event_count: null, filter_options: {
    managers: Array.isArray(filter_options?.managers) ?
      filter_options.managers.filter(item => item.id === scope.managerId) : [],
    primary_services: [], additional_services: [], service_directions: [],
    premises_types: [], sources: [],
    sales_directions: filter_options?.sales_directions || [],
    event_types: filter_options?.event_types || []
  }};
}
