import { describe, expect, it } from "vitest";

import {
  boundsOf,
  clauseOf,
  clausesOf,
  closest,
  dateLabel,
  enumClause,
  formatQuery,
  meetsNumbers,
  numberBounds,
  parseDate,
  parseNumber,
  parseQuery,
  parseTime,
  quickApplied,
  sameSearch,
  toggleQuick,
  type SearchSchema,
} from "./query";
import { suggest } from "./suggest";

const TODAY = new Date(2026, 10, 27);
const SCHEMA: SearchSchema = {
  text: "le nom",
  fields: [
    {
      key: "statut",
      aliases: ["etat"],
      description: "Où en est l'annonce",
      kind: "enum",
      values: [
        { value: "open", label: "ouverte" },
        { value: "closed", label: "complète", aliases: ["complet"] },
        { value: "draft", label: "brouillon" },
      ],
    },
    {
      key: "système",
      aliases: ["systeme"],
      description: "Le système",
      kind: "enum",
      multiple: false,
      negatable: false,
      values: [
        { value: "3", label: "L'Appel de Cthulhu" },
        { value: "7", label: "D&D 5e" },
      ],
    },
    { key: "après", aliases: ["apres"], description: "À partir du", kind: "date" },
  ],
};

describe("parseQuery", () => {
  it("splits free text and filters, values in their canonical form", () => {
    const parsed = parseQuery('Nuit ETAT:Complete,ouverte "deux mots" systeme:"L\'appel de cthulhu"', SCHEMA);
    expect(parsed.errors).toEqual([]);
    expect(parsed.text).toBe("Nuit deux mots");
    expect(clauseOf(parsed, "statut")).toMatchObject({ negated: false, values: ["closed", "open"] });
    expect(clauseOf(parsed, "système")?.values).toEqual(["3"]);
  });

  it("reads a negation", () => {
    expect(clauseOf(parseQuery("-statut:brouillon", SCHEMA), "statut")).toMatchObject({
      negated: true,
      values: ["draft"],
    });
  });

  it("offers a fix for a mistyped key or value", () => {
    const [key] = parseQuery("statu:ouverte", SCHEMA).errors;
    expect(key?.error).toEqual({ message: "filtre inconnu « statu »", fix: "statut:ouverte" });
    const [value] = parseQuery("statut:ouvrte", SCHEMA).errors;
    expect(value?.error?.fix).toBe("statut:ouverte");
  });

  it("refuses what a field does not allow", () => {
    expect(parseQuery("-système:D&D 5e", SCHEMA).errors[0]?.error?.message).toContain("ne peut pas être exclu");
    expect(parseQuery("système:3,7", SCHEMA).errors[0]?.error?.fix).toBe("système:3");
    expect(parseQuery("après:demainn", SCHEMA, TODAY).errors[0]?.error?.message).toContain("date attendue");
  });

  it("waits for the value of a key typed alone", () => {
    const parsed = parseQuery("statut:", SCHEMA);
    expect(parsed.errors).toEqual([]);
    expect(parsed.clauses).toEqual([]);
    expect(parsed.tokens[0]?.pending).toBe(true);
  });

  it("takes everything as text on a list without filters", () => {
    const parsed = parseQuery("https://club-jdr.fr/x 10:30", { fields: [], text: "la liste" });
    expect(parsed.errors).toEqual([]);
    expect(parsed.text).toBe("https://club-jdr.fr/x 10:30");
  });

  it("refuses free text on a list that has none", () => {
    expect(parseQuery("bonjour", { fields: SCHEMA.fields, text: null }).errors).toHaveLength(1);
  });
});

describe("parseDate", () => {
  it("reads absolute and relative dates", () => {
    expect(parseDate("2026-07-03", TODAY)).toBe("2026-07-03");
    expect(parseDate("2026-07-03T14:30", TODAY)).toBe("2026-07-03T14:30");
    expect(parseDate("Aujourd'hui", TODAY)).toBe("2026-11-27");
    expect(parseDate("+7j", TODAY)).toBe("2026-12-04");
    expect(parseDate("hier", TODAY)).toBe("2026-11-26");
  });

  it("rejects impossible dates", () => {
    expect(parseDate("2026-02-30", TODAY)).toBeNull();
    expect(parseDate("2026-07-03T25:00", TODAY)).toBeNull();
    expect(parseDate("bientôt", TODAY)).toBeNull();
  });
});

describe("parseTime", () => {
  it("reads hours, with or without minutes", () => {
    expect(parseTime("19h")).toBe("19:00");
    expect(parseTime("9h30")).toBe("09:30");
    expect(parseTime("20:15")).toBe("20:15");
    expect(parseTime("25h")).toBeNull();
    expect(dateLabel("T19:00")).toBe("19h");
    expect(dateLabel("T09:30")).toBe("9h30");
  });

  it("is accepted only where a field takes times", () => {
    const timed: SearchSchema = { text: null, fields: [{ key: "après", description: "", kind: "date", times: true }] };
    expect(clauseOf(parseQuery("après:19h", timed), "après")?.values).toEqual(["T19:00"]);
    expect(parseQuery("après:19h", SCHEMA).errors).toHaveLength(1);
  });
});

describe("formatQuery", () => {
  it("writes labels, quotes and negations back", () => {
    const [statut, systeme] = SCHEMA.fields;
    expect(formatQuery([[statut!, ["closed"], true], [systeme!, ["3"]], [statut!, []]], "Nuit")).toBe(
      `-statut:complète système:"L'Appel de Cthulhu" Nuit`,
    );
  });

  it("quotes free text that would read as a filter", () => {
    expect(formatQuery([], "Alien: la Colonie")).toBe('"Alien: la Colonie"');
  });
});

describe("closest", () => {
  it("finds a typo, not a different word", () => {
    expect(closest("ouvrete", ["ouverte", "complète"])).toBe("ouverte");
    expect(closest("zzz", ["ouverte", "complète"])).toBeNull();
  });
});

describe("suggest", () => {
  it("lists the filters on an empty field", () => {
    const [group] = suggest("", 0, SCHEMA, TODAY);
    expect(group?.options.map((o) => o.insert)).toEqual(["statut:", "système:", "après:"]);
  });

  it("completes a key, then its values with what is left", () => {
    expect(suggest("sta", 3, SCHEMA)[0]?.options[0]).toMatchObject({ insert: "statut:", continues: true });
    const values = suggest("statut:ouverte,c", 16, SCHEMA)[0]!.options;
    expect(values.map((o) => o.insert)).toEqual(["statut:ouverte,complète "]);
  });

  it("finds values from a word typed alone", () => {
    const groups = suggest("cthu", 4, SCHEMA);
    expect(groups.find((g) => g.title === "Valeurs")?.options[0]?.insert).toBe(`système:"L'Appel de Cthulhu" `);
  });

  it("suggests the fix of an unknown key", () => {
    expect(suggest("stat:ouverte", 4, SCHEMA)[0]).toMatchObject({ title: "Vouliez-vous dire" });
  });

  it("suggests relative dates", () => {
    expect(suggest("après:", 6, SCHEMA)[0]?.options.map((o) => o.label)).toContain("aujourdhui");
  });
});

describe("number filters", () => {
  const NUMBERS: SearchSchema = {
    text: null,
    fields: [{ key: "tentatives", description: "Tentatives", kind: "number" }],
  };

  it("reads a number and its comparison", () => {
    expect(["3", ">3", ">=3", "≥3", "<3", "<=3", "=3", "007"].map(parseNumber)).toEqual([
      "3",
      ">3",
      ">=3",
      ">=3",
      "<3",
      "<=3",
      "3",
      "7",
    ]);
    expect(["", "trois", ">", "3.5", "-2"].map(parseNumber)).toEqual([null, null, null, null, null]);
  });

  it("turns a comparison into inclusive bounds", () => {
    expect(numberBounds("3")).toEqual({ min: 3, max: 3 });
    expect(numberBounds(">3")).toEqual({ min: 4 });
    expect(numberBounds("<=3")).toEqual({ max: 3 });
  });

  it("parses, refuses and formats a number filter", () => {
    const parsed = parseQuery("tentatives:>3 tentatives:<=10", NUMBERS);
    expect(clausesOf(parsed, "tentatives").map((c) => c.values)).toEqual([[">3"], ["<=10"]]);
    expect(boundsOf(clausesOf(parsed, "tentatives"))).toEqual({ min: 4, max: 10 });
    expect(parseQuery("tentatives:beaucoup", NUMBERS).errors[0]?.error?.message).toContain("nombre attendu");
    expect(parseQuery("-tentatives:3", NUMBERS).errors[0]?.error?.message).toContain("ne peut pas être exclu");
    expect(formatQuery([[NUMBERS.fields[0]!, [">=3"]]])).toBe("tentatives:>=3");
  });

  it("keeps a number meeting every condition, never a missing one", () => {
    const clauses = clausesOf(parseQuery("tentatives:>3 tentatives:<10", NUMBERS), "tentatives");
    expect([3, 4, 9, 10].map((n) => meetsNumbers(clauses, n))).toEqual([false, true, true, false]);
    expect(meetsNumbers(clauses, null)).toBe(false);
    expect(meetsNumbers([], null)).toBe(true);
  });

  it("suggests comparisons", () => {
    expect(suggest("tentatives:>", 12, NUMBERS)[0]?.options.map((o) => o.label)).toEqual([">3", ">=3"]);
  });
});

describe("enum clauses", () => {
  const statut = SCHEMA.fields[0]!;

  it("reads as the shorter of the values and the exclusions", () => {
    expect(formatQuery([enumClause(statut, ["open"])])).toBe("statut:ouverte");
    expect(formatQuery([enumClause(statut, ["open", "closed"])])).toBe("-statut:brouillon");
    expect(formatQuery([enumClause(statut, ["open", "closed", "draft"])])).toBe("");
    expect(formatQuery([enumClause(statut, [])])).toBe("");
  });

  it("spells every value out when that still filters", () => {
    const everyValue = { ...statut, everyValueFilters: true };
    expect(formatQuery([enumClause(everyValue, ["open", "closed", "draft"])])).toBe("statut:ouverte,complète,brouillon");
  });
});

describe("sameSearch", () => {
  it("compares clauses and values whatever their order, and the text folded", () => {
    expect(sameSearch("statut:complète,ouverte Été", "ete statut:ouverte,complet", SCHEMA)).toBe(true);
    expect(sameSearch("statut:ouverte", "statut:ouverte système:3", SCHEMA)).toBe(false);
    expect(sameSearch("statut:ouverte", "-statut:ouverte", SCHEMA)).toBe(false);
  });
});

describe("quick queries", () => {
  const toggle = (query: string, quick: string) => toggleQuick(query, quick, SCHEMA);
  const applied = (query: string, quick: string) => quickApplied(query, quick, SCHEMA);

  it("adds a value to the field's clause, and takes it out again", () => {
    expect(toggle("statut:ouverte dragon", "statut:complète")).toBe("-statut:brouillon dragon");
    expect(toggle("", "statut:complète")).toBe("statut:complète");
    expect(toggle("statut:ouverte,complète", "statut:complète")).toBe("statut:ouverte");
    expect(toggle("statut:ouverte", "statut:ouverte")).toBe("");
  });

  it("spells exclusions out", () => {
    expect(toggle("statut:ouverte", "-statut:brouillon")).toBe("-statut:brouillon");
    expect(toggle("", "-statut:brouillon")).toBe("-statut:brouillon");
    expect(toggle("-statut:brouillon", "-statut:brouillon")).toBe("");
    expect(toggle("-statut:brouillon", "statut:brouillon")).toBe("");
  });

  it("shows which ones are pressed", () => {
    expect(applied("statut:ouverte", "statut:ouverte")).toBe(true);
    expect(applied("statut:ouverte", "statut:complète")).toBe(false);
    expect(applied("", "statut:ouverte")).toBe(false);
    expect(applied("-statut:brouillon", "statut:ouverte")).toBe(true);
    expect(applied("-statut:brouillon", "-statut:brouillon")).toBe(true);
    // Brouillon is left out of `statut:ouverte`, but it reads as a choice, not an exclusion.
    expect(applied("statut:ouverte", "-statut:brouillon")).toBe(false);
  });

  it("replaces a one-value field, adds or removes any other clause", () => {
    expect(toggle('système:"D&D 5e"', `système:"L'Appel de Cthulhu"`)).toBe(`système:"L'Appel de Cthulhu"`);
    expect(toggle('système:"D&D 5e" x', 'système:"D&D 5e"')).toBe("x");
    expect(toggle("statut:ouverte", "après:+7j")).toBe("statut:ouverte après:+7j");
    expect(applied("statut:ouverte après:+7j", "après:+7j")).toBe(true);
    expect(toggle("statut:ouverte après:+7j", "après:+7j")).toBe("statut:ouverte");
  });
});
