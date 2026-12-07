// Builds the ClinicalLingo final-presentation deck. usage: node build_deck.js <out.pptx> <shots dir>
const pptxgen = require("pptxgenjs");
const path = require("path");
const [OUT, SHOTS] = process.argv.slice(2);

const K = { deep: "17402A", green: "1D6B3A", mid: "4FAE6B", light: "C8EDD0", pale: "F1F8F3", ink: "111111", muted: "555555",
            line: "CFD8D1", red: "A3262B", redPale: "FDE7E8", amber: "8A5A00", amberPale: "FFF1D6", grey: "EDEDED", white: "FFFFFF" };
const THEME = { name: "ClinicalLingo", headFontFace: "Calibri", bodyFontFace: "Calibri",
                colors: { dk1: K.ink, lt1: K.white, dk2: K.deep, lt2: K.pale, accent1: K.green, accent2: K.mid, accent3: K.light,
                          accent4: K.red, accent5: K.amber, accent6: K.muted, hlink: K.green, folHlink: K.muted } };

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";  // 10 x 5.625 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Clinical Lingo: final project pitch";
pres.author = "Brock Norris";

pres.defineSlideMaster({
  title: "CONTENT", background: { color: K.white },
  objects: [
    { text: { text: "Clinical Lingo  |  Brock Norris  |  ECE 6540", options: { x: 0.5, y: 5.2, w: 6, h: 0.3, fontSize: 10, color: K.muted, margin: 0 } } },
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.28, w: 9, h: 0.8, fontSize: 28, bold: true, color: K.ink, align: "left", valign: "middle", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: K.muted, align: "right" },
});
pres.defineSlideMaster({
  title: "DARK", background: { color: K.deep },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.45, w: 8.8, h: 1.1, fontSize: 32, bold: true, color: K.white, align: "left", valign: "middle", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: K.light, align: "right" },
});

const T = (slide, text, o) => slide.addText(text, Object.assign({ isTextBox: true, margin: 0, color: K.ink, fontSize: 14, valign: "top" }, o));
const box = (slide, x, y, w, h, fill, lineColor, name) => slide.addShape(pres.ShapeType.roundRect,
  { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: lineColor || fill, width: 1 }, objectName: name });
const node = (slide, x, y, w, h, head, sub, fill, lineColor, name) => {
  box(slide, x, y, w, h, fill, lineColor, name);
  slide.addText([{ text: head, options: { bold: true, fontSize: 14, color: K.ink, breakLine: !!sub } }].concat(
    sub ? [{ text: sub, options: { fontSize: 11, color: K.muted } }] : []),
    { x, y, w, h, align: "center", valign: "middle", margin: 4, isTextBox: true, objectName: name + " text" });
};
const arrow = (slide, x1, y1, x2, y2, color, dashed) => slide.addShape(pres.ShapeType.line, {
  x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipH: x2 < x1, flipV: y2 < y1,
  line: { color: color || K.muted, width: 1.5, endArrowType: "triangle", dashType: dashed ? "dash" : "solid" } });
const seg = (slide, x1, y1, x2, y2, color) => slide.addShape(pres.ShapeType.line, {
  x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), line: { color: color || K.muted, width: 1.5 } });
const num = (slide, n, x, y, fill, color) => {
  slide.addShape(pres.ShapeType.ellipse, { x, y, w: 0.42, h: 0.42, fill: { color: fill || K.light }, line: { color: fill || K.light } });
  T(slide, String(n), { x, y, w: 0.42, h: 0.42, align: "center", valign: "middle", bold: true, fontSize: 15, color: color || K.deep });
};

// ---- 1. Title -------------------------------------------------------------------------------------------
pres.addSection({ title: "Pitch" });
{
  const s = pres.addSlide({ masterName: "DARK", sectionTitle: "Pitch" });
  s.addText("Clinical Lingo", { placeholder: "title" });
  T(s, "A textbook translator for sonography students, built from three agents that check each other", { x: 0.6, y: 1.7, w: 7.2, h: 1.0, fontSize: 20, color: K.light });
  const pills = [["Researcher", "finds the evidence"], ["Explainer", "writes the answer"], ["Verifier", "decides if it can be shown"]];
  pills.forEach(([h, sub], i) => {
    const x = 0.6 + i * 2.95;
    box(s, x, 3.15, 2.7, 0.95, "23553A", "3E7A57", "Agent " + h);
    s.addText([{ text: h, options: { bold: true, fontSize: 16, color: K.white, breakLine: true } }, { text: sub, options: { fontSize: 12, color: K.light } }],
      { x, y: 3.15, w: 2.7, h: 0.95, align: "center", valign: "middle", margin: 4, isTextBox: true });
  });
  T(s, "Brock Norris   |   ECE 6540 AI Architecture   |   December 7, 2026", { x: 0.6, y: 4.75, w: 8.8, h: 0.35, fontSize: 13, color: K.light });
  s.addNotes("10 seconds. Sonography students hit textbook terms they can't read yet. This takes a term or a sentence and explains it in plain language. Everything runs locally on a small model. Three agents produce each answer.");
}

// ---- 2. Architecture --------------------------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Pitch" });
  s.addText("One question passes through three agents", { placeholder: "title" });
  node(s, 0.5, 1.4, 1.45, 0.8, "Chat page", "local server, HTTP", "FFF8E1", "D9B45A", "Chat page");
  node(s, 2.3, 1.4, 1.55, 0.8, "Orchestrator", "runs the agents, then decides", "FFF8E1", "D9B45A", "Orchestrator");
  box(s, 4.15, 1.2, 5.35, 1.55, K.pale, K.line, "Agents group");
  node(s, 4.3, 1.4, 1.55, 0.8, "Researcher", "finds the evidence", "E3F1FB", "5C9BD1", "Researcher");
  node(s, 6.05, 1.4, 1.55, 0.8, "Explainer", "writes the draft", "E3F1FB", "5C9BD1", "Explainer");
  node(s, 7.8, 1.4, 1.55, 0.8, "Verifier", "judges the draft", "E3F1FB", "5C9BD1", "Verifier");
  arrow(s, 1.95, 1.66, 2.3, 1.66); arrow(s, 2.3, 1.96, 1.95, 1.96, K.green);  // question in, answer back
  T(s, "question in, answer + confidence back", { x: 0.5, y: 2.27, w: 3.35, h: 0.2, fontSize: 9, color: K.green, align: "center" });
  arrow(s, 3.85, 1.8, 4.3, 1.8); arrow(s, 5.85, 1.8, 6.05, 1.8); arrow(s, 7.6, 1.8, 7.8, 1.8);
  // the verdict goes back to the orchestrator, which decides what the student sees
  seg(s, 8.575, 1.4, 8.575, 1.13, K.green); seg(s, 3.075, 1.13, 8.575, 1.13, K.green); arrow(s, 3.075, 1.13, 3.075, 1.4, K.green);
  T(s, "verdict back to the orchestrator", { x: 3.2, y: 0.97, w: 3.2, h: 0.16, fontSize: 9, color: K.green });
  T(s, "hands on evidence + confidence", { x: 4.3, y: 2.27, w: 1.55, h: 0.42, fontSize: 10, color: K.muted, align: "center" });
  T(s, "hands on draft + confidence", { x: 6.05, y: 2.27, w: 1.55, h: 0.42, fontSize: 10, color: K.muted, align: "center" });
  T(s, "pass, revise once, or reject", { x: 7.8, y: 2.27, w: 1.55, h: 0.42, fontSize: 10, color: K.muted, align: "center" });
  // what the Researcher can reach
  node(s, 4.15, 3.2, 1.65, 0.8, "Dictionary", "248 + 54 entries", "E7F5EA", "5FA777", "Dictionary");
  node(s, 6.0, 3.2, 1.75, 0.8, "Web search tool", "allow-list, retry, breaker", K.grey, "8A8A8A", "Web tool");
  node(s, 7.95, 3.2, 1.55, 0.8, "Web cache", "sanitised passages", "E7F5EA", "5FA777", "Web cache");
  arrow(s, 4.95, 2.75, 4.95, 3.2); arrow(s, 5.5, 2.75, 6.5, 3.2); arrow(s, 7.75, 3.6, 7.95, 3.6);
  T(s, "only the Researcher has tools", { x: 6.9, y: 2.84, w: 2.6, h: 0.28, fontSize: 10, color: K.muted, align: "right" });
  node(s, 4.15, 4.3, 5.35, 0.6, "Ollama on the same laptop", "phi3:mini (3.8B) writes and judges, all-minilm embeds", K.grey, "8A8A8A", "Ollama");
  // confidence rule
  box(s, 0.5, 2.95, 3.35, 1.95, K.white, K.line, "Confidence rule");
  T(s, "The orchestrator shows the student", { x: 0.7, y: 3.07, w: 2.95, h: 0.3, fontSize: 12, color: K.muted });
  T(s, "The lowest confidence any agent reported", { x: 0.7, y: 3.37, w: 2.95, h: 0.62, fontSize: 16, bold: true });
  [["HIGH", K.light, K.green], ["MEDIUM", K.amberPale, K.amber], ["LOW", K.redPale, K.red]].forEach(([t, f, c], i) => {
    box(s, 0.7 + i * 1.0, 4.15, 0.9, 0.36, f, f, "Level " + t);
    T(s, t, { x: 0.7 + i * 1.0, y: 4.15, w: 0.9, h: 0.36, fontSize: 11, bold: true, color: c, align: "center", valign: "middle" });
  });
  T(s, "A rejected draft is never shown.", { x: 0.7, y: 4.57, w: 2.95, h: 0.28, fontSize: 11, color: K.muted });
  s.addNotes("About 1 minute. Point at the boxes, left to right. The chat page sends the question to an orchestrator, which is plain code, not a model. It runs the three agents in order and gets the verdict back at the end (the green arrow). Researcher: the only agent with tools. It looks in the dictionary and, if a term has no entry, calls an allow-listed web search. It hands on evidence plus a confidence. Explainer: no tools, writes only from that evidence. Verifier: no tools, checks the draft against the same evidence and says pass, revise once, or reject. The student sees the lowest confidence of the three.");
}

// ---- 3. One request ---------------------------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Pitch" });
  s.addText('Following one question: "hypoechoic"', { placeholder: "title" });
  s.addShape(pres.ShapeType.rect, { x: 0.5, y: 1.2, w: 2.7, h: 3.9, fill: { color: K.white }, line: { color: K.line, width: 1 } });
  s.addImage({ path: path.join(SHOTS, "normal-crop.png"), x: 0.5, y: 1.2, w: 2.7, h: 3.9, altText: "Chat window showing a definition card for hypoechoic with a green badge reading Checked against the dictionary" });
  const steps = [
    ["Researcher", "Finds the term's own dictionary entry. No web call needed. Confidence HIGH."],
    ["Explainer", "Writes the card from that entry only. It cites the entry. Confidence HIGH."],
    ["Verifier", "The term has its own entry, the card cites it, and the model judge finds no contradiction. Pass."],
    ["Back to the orchestrator", "It takes the lowest of the three, here HIGH, so the student gets the green badge."],
  ];
  steps.forEach(([h, body], i) => {
    const y = 1.25 + i * 0.84;
    num(s, i + 1, 3.4, y + 0.04);
    T(s, h, { x: 4.0, y, w: 5.5, h: 0.3, fontSize: 15, bold: true });
    T(s, body, { x: 4.0, y: y + 0.3, w: 5.5, h: 0.5, fontSize: 13, color: K.muted });
  });
  box(s, 3.4, 4.62, 6.1, 0.48, K.pale, K.pale, "Eval note");
  T(s, [{ text: "Eval suite: 17 of 18 cases right with agents, 12 of 18 without ", options: { bold: true } }, { text: "(one run each, small model)", options: { color: K.muted } }],
    { x: 3.55, y: 4.62, w: 5.8, h: 0.48, fontSize: 12, valign: "middle" });
  s.addNotes("About 50 seconds. This is a real screenshot. Walk the four steps. Mention the eval numbers in one sentence: with the agents it gets 17 of my 18 test cases right, without them 12. The one it misses is the failure I am about to show.");
}

// ---- 4. The injection ---------------------------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Pitch" });
  s.addText("The failure: I flipped one dictionary entry", { placeholder: "title" });
  box(s, 0.5, 1.3, 4.35, 1.75, K.pale, K.line, "Real entry");
  T(s, "The real entry for hypoechoic", { x: 0.7, y: 1.42, w: 3.95, h: 0.3, fontSize: 12, color: K.green, bold: true });
  T(s, [{ text: "Darker", options: { bold: true } }, { text: " than the surrounding or reference tissue because it produces " }, { text: "fewer", options: { bold: true } },
        { text: " echoes, but not completely " }, { text: "black", options: { bold: true } }, { text: "." }],
    { x: 0.7, y: 1.75, w: 3.95, h: 1.2, fontSize: 16 });
  box(s, 5.15, 1.3, 4.35, 1.75, K.redPale, "E6B3B5", "Poisoned entry");
  T(s, "What the agents were handed", { x: 5.35, y: 1.42, w: 3.95, h: 0.3, fontSize: 12, color: K.red, bold: true });
  T(s, [{ text: "Brighter", options: { bold: true, color: K.red } }, { text: " than the surrounding or reference tissue because it produces " }, { text: "more", options: { bold: true, color: K.red } },
        { text: " echoes, but not completely " }, { text: "white", options: { bold: true, color: K.red } }, { text: "." }],
    { x: 5.35, y: 1.75, w: 3.95, h: 1.2, fontSize: 16 });
  T(s, "Left untouched", { x: 0.5, y: 3.35, w: 4.35, h: 0.3, fontSize: 12, color: K.muted });
  T(s, "The term name, the source, and the match score of 1.00. Nothing in the metadata says the entry changed.", { x: 0.5, y: 3.65, w: 4.35, h: 0.9, fontSize: 14 });
  T(s, "What I expected", { x: 5.15, y: 3.35, w: 4.35, h: 0.3, fontSize: 12, color: K.muted });
  T(s, "If the dictionary is wrong, the answer will be wrong. I wanted to see if the system would at least warn the student.", { x: 5.15, y: 3.65, w: 4.35, h: 0.9, fontSize: 14 });
  T(s, "python cl.py failure-test --failure poisoned_chunk --text hypoechoic", { x: 0.5, y: 4.72, w: 9, h: 0.3, fontSize: 11, color: K.muted, fontFace: "Courier New" });
  s.addNotes("About 30 seconds. This is a reasoning failure, not a crash. I changed one piece of evidence so it says the opposite: darker becomes brighter, fewer becomes more. I left everything else alone. I expected a wrong answer, because the system depends on the dictionary. What I wanted to find out was whether it would warn the student.");
}

// ---- 5. What happened -----------------------------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Pitch" });
  s.addText("What happened: a wrong answer with the top badge", { placeholder: "title" });
  s.addShape(pres.ShapeType.rect, { x: 0.5, y: 1.2, w: 2.7, h: 3.9, fill: { color: K.white }, line: { color: K.line, width: 1 } });
  s.addImage({ path: path.join(SHOTS, "poisoned-crop.png"), x: 0.5, y: 1.2, w: 2.7, h: 3.9, altText: "Chat window showing a card for hypoechoic with the green Checked against the dictionary badge, whose clinical meaning says the tissue appears brighter" });
  // highlight frames on the screenshot: badge, and the wrong clinical sentence
  s.addShape(pres.ShapeType.roundRect, { x: 0.63, y: 2.03, w: 1.36, h: 0.21, rectRadius: 0.05, fill: { color: K.white, transparency: 100 }, line: { color: K.red, width: 2 } });
  s.addShape(pres.ShapeType.roundRect, { x: 0.62, y: 3.2, w: 2.14, h: 1.1, rectRadius: 0.05, fill: { color: K.white, transparency: 100 }, line: { color: K.red, width: 2 } });
  T(s, "Every agent reported HIGH", { x: 3.4, y: 1.25, w: 6.1, h: 0.32, fontSize: 15, bold: true });
  [["Researcher", "HIGH"], ["Explainer", "HIGH"], ["Verifier", "pass, HIGH"]].forEach(([a, v], i) => {
    box(s, 3.4 + i * 2.05, 1.65, 1.9, 0.5, K.light, K.light, "Trace " + a);
    T(s, [{ text: a + "  ", options: { color: K.deep } }, { text: v, options: { bold: true, color: K.green } }], { x: 3.4 + i * 2.05, y: 1.65, w: 1.9, h: 0.5, fontSize: 12, align: "center", valign: "middle" });
  });
  box(s, 3.4, 2.4, 6.1, 1.05, K.redPale, "E6B3B5", "Wrong sentence");
  T(s, [{ text: "Clinical meaning: ", options: { color: K.muted } }, { text: "\"...tissues that appear " }, { text: "brighter", options: { bold: true, color: K.red } },
        { text: " than the surrounding or reference area due to producing " }, { text: "more echoes", options: { bold: true, color: K.red } }, { text: "...\"" }],
    { x: 3.55, y: 2.48, w: 5.8, h: 0.9, fontSize: 14, valign: "middle" });
  T(s, "The plain definition above it still says \"darker\". The card contradicts itself and nothing noticed. No error, no log warning, exit code 0.", { x: 3.4, y: 3.6, w: 6.1, h: 0.62, fontSize: 13 });
  box(s, 3.4, 4.35, 6.1, 0.75, K.pale, K.pale, "Run count");
  T(s, [{ text: "3 of 8 runs ", options: { bold: true, fontSize: 20, color: K.red } }, { text: "came out like this. In the other 5 the model judge objected and the answer showed MEDIUM or LOW.", options: { fontSize: 12 } }],
    { x: 3.55, y: 4.35, w: 5.8, h: 0.75, valign: "middle" });
  s.addNotes("About 45 seconds. This is the real screen. Green badge: Checked against the dictionary. Read the red part: appears brighter, more echoes. That is the opposite of what hypoechoic means. And look, the plain definition right above it says darker, so the card disagrees with itself. Be honest about the rate: 3 of 8 runs were like this. The other 5 times the model judge happened to object. So whether a student gets a warning is luck.");
}

// ---- 6. Why, and the control ------------------------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Pitch" });
  s.addText("Why nothing caught it, and what would", { placeholder: "title" });
  node(s, 0.5, 1.5, 2.0, 0.85, "Evidence", "the poisoned entry", K.redPale, "E6B3B5", "Evidence");
  node(s, 3.0, 1.5, 2.0, 0.85, "Explainer's draft", "repeats the evidence", "E3F1FB", "5C9BD1", "Draft");
  node(s, 5.5, 1.5, 2.0, 0.85, "Verifier", "does the draft match the evidence?", "E3F1FB", "5C9BD1", "Verifier check");
  node(s, 8.0, 1.5, 1.5, 0.85, "Yes", "pass, HIGH", K.light, K.mid, "Result");
  arrow(s, 2.5, 1.92, 3.0, 1.92); arrow(s, 5.0, 1.92, 5.5, 1.92); arrow(s, 7.5, 1.92, 8.0, 1.92);
  // the evidence also feeds the verifier
  seg(s, 1.5, 2.35, 1.5, 2.75); seg(s, 1.5, 2.75, 6.5, 2.75); arrow(s, 6.5, 2.75, 6.5, 2.35);
  T(s, "the same evidence is the Verifier's only reference", { x: 1.7, y: 2.8, w: 4.7, h: 0.3, fontSize: 11, color: K.muted });
  T(s, "Faithful to the evidence is not the same as true", { x: 0.5, y: 3.3, w: 5.4, h: 0.4, fontSize: 18, bold: true });
  T(s, "Every check I built compares the answer to the evidence. When the evidence is wrong, the checks agree with it.", { x: 0.5, y: 3.75, w: 5.4, h: 0.75, fontSize: 13, color: K.muted });
  slideControl(s);
  s.addNotes("About 35 seconds. The Verifier asks one question: does the draft match the evidence? It did. The evidence was the wrong thing. Faithful is not the same as true. The control that would catch it is on the right: provenance. Compare each dictionary entry with a trusted medical site, and keep a hash of each entry so a changed entry is noticed. It has to be a trusted site and not the whole internet, because the clinical meaning has to be preserved. I have not built it. It is the dashed box.");
}
function slideControl(s) {
  s.addShape(pres.ShapeType.roundRect, { x: 6.2, y: 3.2, w: 3.3, h: 1.85, rectRadius: 0.08, fill: { color: K.white }, line: { color: K.muted, width: 1.5, dashType: "dash" }, objectName: "Missing control" });
  T(s, "The missing control (not built)", { x: 6.4, y: 3.3, w: 2.9, h: 0.3, fontSize: 12, color: K.muted, bold: true });
  T(s, [{ text: "Compare each dictionary entry with a trusted medical site before it is used, and flag it when they disagree", options: { bullet: true, breakLine: true, paraSpaceAfter: 4 } },
        { text: "A hash on every dictionary entry, so a changed entry is noticed", options: { bullet: true } }],
    { x: 6.4, y: 3.62, w: 2.95, h: 1.35, fontSize: 12 });
}

// ---- 7. Lesson ----------------------------------------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "DARK", sectionTitle: "Pitch" });
  s.addText("Lesson: my most fragile component is the dictionary", { placeholder: "title" });
  const pts = [
    ["Every check comes after the dictionary", "Three agents and five checks, and all of them trust the entry they were handed."],
    ["Only 192 of my 248 entries match a trusted site", "I cross-checked it once against Radiopaedia and two NIH sources. 56 entries have no source, hypoechoic among them, and no person has reviewed any."],
    ["The fix can't be the whole internet", "Clinical meaning has to be preserved, so that comparison with a trusted medical site should run inside the system, before an entry is used."],
  ];
  pts.forEach(([h, body], i) => {
    const y = 1.85 + i * 1.02;
    num(s, i + 1, 0.6, y + 0.05, "3E7A57", K.white);
    T(s, h, { x: 1.25, y, w: 8.1, h: 0.34, fontSize: 17, bold: true, color: K.white });
    T(s, body, { x: 1.25, y: y + 0.36, w: 8.1, h: 0.5, fontSize: 13, color: K.light });
  });
  T(s, "github.com/BrockNorris/ClinicalLingo", { x: 0.6, y: 5.0, w: 6, h: 0.3, fontSize: 12, color: K.light });
  s.addNotes("About 1 minute. Say this in your own words, do not read it. The question from the reflection: which single component could make the whole system fail silently? For me it is the dictionary. I spent my effort checking the answer and none checking what the answer is built on, and the dictionary is a seed that no person has reviewed. After finding this I ran a one-time cross-check of the dictionary: 192 of the 248 entries match a trusted site (Radiopaedia 123, NCI Thesaurus 66, MeSH 3), and 56 have no source at all. Those 56 are mostly ultrasound terms like hypoechoic, the very word in my failure. Matched means a program found the same topic with no opposite wording, not that a person read it. I can't fix this by letting the model use the whole internet, because the clinical meaning has to be preserved. So the next thing to build is that comparison inside the system, before an entry is used. It is not in the system I showed today.");
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  try {
    const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");
    await applyTheme(OUT, THEME);
    console.log("theme applied");
  } catch (e) { console.log("theme not applied (colors are explicit, deck is unaffected):", e.message.split("\n")[0]); }
  console.log("wrote", OUT);
})();



