// Generated from data/export/schema.json by web/scripts/generate-export-types.py.

export type OpinionText = string;

export type Id = string;

export type Code = string;

export type Sha256 = string;

export type Date = string;

export type NullableDate = Date | null;

export type Digits = string;

export type Positive = string;

export type Pair = {
  a: Id;
  b: Id;
  quote?: OpinionText;
  cite?: OpinionText;
};

export type Person = {
  id: Id;
  name: string;
  sex: "F" | "M" | null;
  born_from: NullableDate;
  born_to: NullableDate;
  died_from: NullableDate;
  died_to: NullableDate;
  alive_on: NullableDate;
  spouse_election: string | null;
  quote?: OpinionText;
  cite?: OpinionText;
  evidence?: Record<string, Array<OpinionText>>;
};

export type NodeId = string;

export type Key = string;

export type StoreValue = string | boolean | bigint | Array<string | boolean | bigint>;

export type StoreProperties = Record<Key, StoreValue>;

export type StoreDates = Record<Key, Date>;

export type StoreNode = {
  labels: Array<"Rule" | "Quote" | "SurvivorshipRule">;
  properties: StoreProperties;
  dates: StoreDates;
};

export type StoreRelationship = {
  type: "QUOTES" | "STATED_BY";
  start: NodeId;
  end: NodeId;
  properties: StoreProperties;
  dates: StoreDates;
};

export type Constraint = {
  name: string;
  type: string;
  entityType: "NODE" | "RELATIONSHIP";
  labelsOrTypes: Array<string>;
  properties: Array<string> | null;
  ownedIndex: string | null;
  propertyType: string | null;
  enforcedLabel: string | null;
};

export type FamilyExport = {
  note: string;
  family_id: Id;
  title: string;
  set: "development" | "held-out" | "test-vector" | "rules-only";
  mode: "release";
  relate_version: "1.5.0";
  rules_sha256: Sha256;
  engine_sha256: Sha256;
  facts: {
    people: Array<Person>;
    child_of: Array<{
      child: Id;
      parent: Id;
      quote?: OpinionText;
      cite?: OpinionText;
    }>;
    married: Array<Pair>;
    died_with: Array<Pair>;
    tracts: Array<{
      id: Id;
      name: string;
      quote?: OpinionText;
      cite?: OpinionText;
    }>;
    held: Array<{
      person: Id;
      tract: Id;
      num: Digits;
      den: Positive;
      quote?: OpinionText;
      cite?: OpinionText;
    }>;
  };
  deaths: Array<{
    person: Id;
    settled: boolean;
    era: string | null;
    person_checked: boolean;
    codes: Array<Code>;
    shares: Array<{
      heir: Id;
      num: Positive;
      den: Positive;
      quote_id: string;
    }>;
    assumptions?: Array<string>;
    messages?: Array<string>;
    fixes?: Array<string>;
    code_quotes?: Array<null | {
      era: string;
      quote_id: string;
      sentence: string;
    }>;
  }>;
  quotes: Array<{
    era: string;
    id: string;
    cite: string;
    text: string;
    reading_text: string;
    url: string;
  }>;
  refusal_quotes?: Array<{
    era: string;
    id: string;
    cite: string;
    text: string;
    reading_text: string;
    url: string;
  }>;
  to_settle?: {
    as_of: Date;
    death: Id;
    codes: Array<Code>;
    messages: Array<string>;
    fixes: Array<string>;
    owners: bigint;
    of_owners: bigint;
    holds: Array<{
      tract: Id;
      num: Positive;
      den: Positive;
    }>;
    waiting: Array<{
      person: Id;
      holds: Array<{
        tract: Id;
        num: Positive;
        den: Positive;
      }>;
    }>;
    lines: Array<string>;
  };
  expected: Record<Date, Array<{
    tract: Id;
    owner: Id;
    num: Positive;
    den: Positive;
    paths: bigint;
    died_unsettled: boolean;
  }>>;
  store?: {
    ontology: string;
    constraints: Array<Constraint>;
    nodes: Array<StoreNode>;
    relationships: Array<StoreRelationship>;
  };
};
