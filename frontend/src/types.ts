export type TokenPair = {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
};

export type AuthUser = {
  username: string;
  role: "admin" | "user" | string;
};

export type Item = {
  id: number;
  sku: string;
  status: string;
  warehouse_id: number;
  created_at: string;
};

export type FilterCondition = {
  field: "id" | "sku" | "status" | "warehouse_id" | "created_at";
  op: "=" | "!=" | ">" | "<" | "like" | "in" | "is null";
  value?: string | number | boolean | null | Array<string | number | boolean | null>;
};

export type SearchRequest = {
  filters: FilterCondition[];
  page: number;
  page_size: number;
  sort_by: FilterCondition["field"];
  sort_dir: "asc" | "desc";
};

export type SearchResponse = {
  items: Item[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
  sort_by: FilterCondition["field"];
  sort_dir: "asc" | "desc";
};
