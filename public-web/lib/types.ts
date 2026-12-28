export type PublicInstitution = {
  id: number;
  slug: string;
  name_bn: string;
  name_en: string | null;
  short: string | null;
  category: string | null;
  aliases: string[];
  official_url: string | null;
  logo_url: string | null;
};

export type PublicCycle = {
  id: number;
  institution_id: number;
  session: string;
  active: boolean;
  apply_url: string | null;
  admit_url: string | null;
  result_url: string | null;
  application_fee_bn: string | null;
  eligibility_bn: string | null;
  eligibility_rules: unknown;
  exam_pattern_bn: string | null;
  negative_marking_bn: string | null;
  second_time_bn: string | null;
  exam_centers_bn: string | null;
  verified_at: string | null;
  /** The official notice the stored facts were compared with; null when nobody has done so. */
  facts_url: string | null;
};

export type PublicUnit = {
  id: number;
  cycle_id: number;
  code: string;
  name_bn: string;
};

export type PublicEvent = {
  id: number;
  cycle_id: number;
  unit_id: number | null;
  event_type: string;
  date: string | null;
  end_date: string | null;
  time_text: string | null;
  display_bn: string | null;
  verification: "official" | "admin_approved";
  document: { url: string; title: string | null } | null;
};

export type PublicChange = {
  id: number;
  entity: string;
  entity_id: number;
  field: string;
  old_value: string | null;
  new_value: string | null;
  created_at: string;
};
