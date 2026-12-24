export const assetFields = [
  {
    field: "asset_ips",
    query: "linked_ip",
    label: "IP",
    example: "192.0.2.10",
  },
  {
    field: "asset_hosts",
    query: "linked_host",
    label: "主机",
    example: "app.example.org",
  },
  {
    field: "asset_companies",
    query: "linked_company",
    label: "公司",
    example: "示例公司",
  },
] as const;

export type AssetQuery = (typeof assetFields)[number]["query"];
type AssetRow = Partial<
  Record<(typeof assetFields)[number]["field"], string[]>
>;
export function linkedAssets(row: AssetRow, compact = false) {
  const links = assetFields.flatMap(({ field, query, label }) =>
    (row[field] || []).map((value, index) => ({ query, label, value, index })),
  );
  // In compact rows show one of each kind before additional values.
  return compact ? links.sort((a, b) => a.index - b.index) : links;
}
