const formats = new Map<string, Intl.DateTimeFormat>();

// Keep dates sortable and independent of the browser's locale and time zone.
export function projectTime(
  value: string | undefined,
  zone: string,
  dateOnly = false,
) {
  if (!value || !zone) return "";
  const time = new Date(value);
  if (Number.isNaN(time.getTime())) return "";
  let format = formats.get(zone);
  if (!format) {
    format = new Intl.DateTimeFormat("sv-SE", {
      timeZone: zone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    });
    formats.set(zone, format);
  }
  const text = format.format(time);
  return dateOnly ? text.slice(0, 10) : text;
}
