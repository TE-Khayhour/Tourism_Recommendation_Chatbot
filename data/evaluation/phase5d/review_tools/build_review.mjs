import fs from "node:fs/promises";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const base = dirname(dirname(fileURLToPath(import.meta.url)));
const require = createRequire(join(process.env.PHASE5D_NODE_MODULES, "../package.json"));
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(require.resolve("@oai/artifact-tool")));
const read = async (name) => JSON.parse(await fs.readFile(join(base, name), "utf8"));
const training = (await fs.readFile(join(base, "training_triplets_draft.jsonl"), "utf8"))
  .trim().split("\n").map(line => JSON.parse(line));
const summary = await read("dataset_summary.json");
const overlap = await read("overlap_screen.json");
const book = Workbook.create();
const expected = {};
const col = (index) => String.fromCharCode(65 + index);

function limits(s) {
  return "Admission USD · local " + (s.listed_local_usd ?? "unknown") + " / international " + (s.listed_foreign_usd ?? "unknown")
    + " · Estimate " + (s.estimated_visit_minutes ?? "unknown") + " min";
}

function sheet(name, intro, headers, values, widths, options = {}) {
  assert(values.every(row => row.length === headers.length), name);
  const view = book.worksheets.add(name);
  expected[name] = { headers, values };
  view.showGridLines = false;
  view.tabColor = name.startsWith("Test") ? "#8A4C30" : options.inputs != null ? "#24746D" : "#1F4163";
  const end = col(headers.length - 1);
  const last = values.length + 3;
  for (const [i, width] of widths.entries()) {
    const letter = col(i);
    view.getRange(letter + "1:" + letter + last).format.columnWidthPx = width;
  }
  const area = view.getRange("A1:" + end + last);
  area.format.font = { name: "Aptos", size: 11, color: "#1F3448" };
  area.format.wrapText = true;
  area.format.verticalAlignment = "center";
  view.getRange("A1:" + end + "1").merge();
  view.getRange("A1").values = [[name]];
  view.getRange("A1:" + end + "1").format = {
    fill: "#193957", font: { name: "Aptos", size: 19, color: "#FFFFFF", bold: true }, rowHeightPx: 42,
  };
  view.getRange("A2:" + end + "2").merge();
  view.getRange("A2").values = [[intro]];
  view.getRange("A2:" + end + "2").format.rowHeightPx = 41;
  view.getRange("A2:" + end + "2").format.fill = "#E6EEF6";
  view.getRange("A3:" + end + "3").values = [headers];
  view.getRange("A3:" + end + "3").format = {
    fill: "#28666B", font: { name: "Aptos", bold: true, color: "#FFFFFF" }, wrapText: true, rowHeightPx: 38,
  };
  view.getRange("A4:" + end + last).values = values;
  view.getRange("A4:" + end + last).format.rowHeightPx = options.height ?? 103;
  view.getRange("A4:A" + last).format.font = { name: "Aptos", bold: true, color: "#193957" };
  if (options.inputs != null) {
    const first = col(options.inputs);
    view.getRange(first + "3:" + end + "3").format.fill = "#775523";
    view.getRange(first + "4:" + end + last).format.fill = "#FFF3D6";
    view.getRange(first + "4:" + first + last).dataValidation = {
      rule: { type: "list", values: options.decisions ?? ["Approve", "Revise", "Reject", "Unjudged"] },
    };
  }
  if (options.grade != null) {
    const letter = col(options.grade);
    view.getRange(letter + "4:" + letter + last).dataValidation = {
      rule: { type: "whole", operator: "between", formula1: 0, formula2: 2 },
    };
  }
  view.freezePanes.freezeRows(3);
}

sheet("Read me", "Phase 5D.1 · Workbook-derived drafts. Test tabs are for evaluation reviewers and must stay outside training decisions.",
  ["Step", "Review instructions"], [
    ["1 · Preserve the draft", "Save a separate reviewed copy. Blue and green headers identify catalogue evidence and draft proposals. Enter decisions in the amber reviewer fields."],
    ["2 · Training triplets", "Check that the positive supports the full request and the negative would not satisfy it. Revise or reject weak positives, plausible negatives, and redundant variants. Add a reason. Inherited approvals record Phase 4A provenance."],
    ["3 · Query checks", "Check that each validation or test query is realistic, answerable, and distinct from training and other evaluation requests. Review nearby matches on Overlap review."],
    ["4 · Grade every candidate", "2 = direct match with documented support for mandatory requirements. 1 = partial match that meets mandatory requirements but misses a preference. 0 = failed hard constraint or a defensible mismatch."],
    ["5 · Uncertainty", "When evidence is insufficient, enter Unjudged and leave the reviewed grade blank. Unknown prices and visit estimates stay distinct from zero. A plausible match should never be used as a negative."],
    ["6 · Save evidence-based decisions", "Enter a review status, numeric grade where applicable, and a brief evidence note. Evaluate the request and catalogue evidence without access to model rankings. Review proposed zeros as well as apparent matches."],
    ["7 · Keep test isolated", "Keep reviewed test requests, labels, and notes out of supervised training and model selection. Lock the checkpoint, settings, and rankings before test scoring."],
    ["Source and scope", "Attractions row numbers refer to the frozen workbook. Standard listed visitor admission and estimated visit time are separate from optional fees and transport. JSON drafts carry the source URLs, constraints and full search texts."],
  ], [227, 750], {height: 69});

sheet("Training triplets", "Check the full anchor and both candidates. Phase 4A approvals are historical. Phase 5D reviewer fields are blank.",
  ["Triplet ID", "Family", "Destination", "Anchor query", "Positive ID and name", "Positive evidence",
    "Negative ID and name", "Negative evidence", "Draft negative rationale", "Origin", "Decision", "Reviewer notes"],
  training.map(row => [
    row.example_id, row.query_family, row.destination, row.query,
    row.positive_id + " · " + row.positive_source.name,
    "Row " + row.positive_source.row + " · " + row.positive_excerpt + "\n" + row.positive_source.description
      + "\n" + limits(row.positive_source),
    row.negative_id + " · " + row.negative_source.name,
    "Row " + row.negative_source.row + " · " + row.negative_source.description + "\n" + limits(row.negative_source),
    row.negative_reason, row.prior_approval ? "Phase 4A approved" : row.query_style, null, null,
  ]), [110, 168, 128, 315, 210, 410, 215, 380, 305, 120, 106, 248], {inputs: 10, height: 140});

for (const [split, label] of [["validation", "Validation"], ["test", "Test"]]) {
  const queries = await read(split + "_queries_draft.json");
  const judgments = await read(split + "_judgments_draft.json");
  sheet(label + " queries", queries.length + " new requests. Each pool includes all catalogue attractions in the requested destination.",
    ["Query ID", "Destination", "Request", "Draft grading focus", "Pool size", "Decision", "Reviewer notes"],
    queries.map(row => [row.query_id, row.destination, row.query_text, row.criterion, row.candidate_attraction_ids.length, null, null]),
    [95, 142, 410, 470, 85, 112, 260], {inputs: 5, height: 84});
  sheet(label + " judgments", "Use the full request and catalogue evidence. Mark Unjudged and leave the reviewed grade blank when evidence is insufficient.",
    ["Query ID", "Attraction ID", "Name", "Request", "Catalogue evidence", "Draft grade", "Draft rationale", "Review status", "Reviewed grade", "Reviewer notes"],
    judgments.map(row => {
      const q = queries.find(q => q.query_id === row.query_id);
      const s = row.source;
      const text = [
        "Row " + s.row + " · " + s.description,
        limits(s),
        "Listed access · " + (s.listed_days || "unknown") + " · " + (s.listed_hours || "unknown"),
        s.ticket_conditions,
      ].filter(Boolean).join("\n");
      return [row.query_id, row.attraction_id, s.name, q.query_text, text,
        row.draft_grade, row.draft_reason, null, null, null];
    }), [92, 115, 210, 330, 515, 78, 330, 106, 89, 250], {inputs: 7, grade: 8, height: 172});
}

const reviewPairs = [...overlap.flagged_pairs, ...(overlap.editorial_watch_list ?? [])];
sheet("Overlap review", "The score is a screening signal. Compare intent and constraints before marking requests as distinct or near duplicates.",
  ["Scan", "Left ID", "Right ID", "Left request", "Right request", "Cosine", "Token similarity", "Decision", "Reviewer notes"],
  reviewPairs.map(row => [row.scan, row.left_id, row.right_id, row.left, row.right, row.cosine, row.jaccard, null, null]),
  [175, 138, 234, 360, 378, 75, 91, 113, 218], {inputs: 7, height: 100, decisions: ["Distinct", "Near duplicate", "Needs review"]});

sheet("Coverage", "Counts describe the proposed dataset. The workbook has no newly approved decisions.", ["Group", "Item", "Count"],
  [["Overall", "Training triplets", summary.training_triplets], ["Overall", "Unique training queries", summary.training_queries],
   ["Overall", "Positive attraction IDs", summary.positive_ids], ["Overall", "Negative attraction IDs", summary.negative_ids],
   ...Object.entries(summary.by_destination).sort().map(([key, value]) => ["Training by destination", key, value]),
   ...Object.entries(summary.by_positive_category).sort().map(([key, value]) => ["Positive category", key, value]),
   ...Object.entries(summary.by_negative_category).sort().map(([key, value]) => ["Negative category", key, value])],
  [230, 400, 120], {height: 30});

book.recalculate();
for (const [name, { headers, values }] of Object.entries(expected)) {
  const view = book.worksheets.getItem(name);
  assert.deepEqual(view.getRange("A3:" + col(headers.length - 1) + "3").values[0], headers);
  assert.equal(view.getRange("A" + (values.length + 3)).values[0][0], values.at(-1)[0]);
}
for (const [name, range] of [["Read me", "A1:B8"], ["Training triplets", "A1:F7"], ["Validation judgments", "D1:J6"]]) {
  const preview = await book.render({sheetName: name, range, scale: 0.86, format: "png"});
  await fs.writeFile(join(base, "review_tools", "preview_" + name.replaceAll(" ", "_") + ".png"),
    new Uint8Array(await preview.arrayBuffer()));
}
await (await SpreadsheetFile.exportXlsx(book)).save(join(base, "phase5d1_manual_review_draft.xlsx"));
console.log("Exported", Object.keys(expected).length, "review and reference sheets.");
