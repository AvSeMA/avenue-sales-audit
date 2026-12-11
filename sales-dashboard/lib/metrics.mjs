export function ratio(numerator, denominator) {
  if (numerator == null || denominator == null || denominator === 0) return null;
  return (numerator / denominator) * 100;
}

export function changePercent(current, previous) {
  if (current == null || previous == null || previous === 0) return null;
  return ((current / previous) - 1) * 100;
}

export function previousPeriod(dateFrom, dateTo) {
  const start = new Date(`${dateFrom}T00:00:00Z`);
  const end = new Date(`${dateTo}T00:00:00Z`);
  const days = Math.floor((end - start) / 86400000) + 1;
  if (!Number.isFinite(days) || days <= 0) throw new RangeError("Invalid date interval");
  const previousTo = new Date(start.getTime() - 86400000);
  const previousFrom = new Date(previousTo.getTime() - ((days - 1) * 86400000));
  return { dateFrom: previousFrom.toISOString().slice(0, 10), dateTo: previousTo.toISOString().slice(0, 10) };
}

export function nullableSum(values) {
  const present = values.filter((value) => value !== null && value !== undefined);
  return present.length ? present.reduce((sum, value) => sum + value, 0) : null;
}
