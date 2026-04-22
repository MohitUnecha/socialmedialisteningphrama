from __future__ import annotations

import html
import zipfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "asteron_codex_fruition_story.pptx"

SLIDE_W = 12_192_000
SLIDE_H = 6_858_000
EMU = 9525

BLUE = "0B66B2"
BLUE_DARK = "074B86"
BLUE_PALE = "EAF6FF"
CYAN = "1A87D2"
INK = "172B3A"
MUTED = "5E7382"
LINE = "D2E7F8"
GREEN = "0F9D58"
RED = "B42318"
RED_PALE = "FEE4DF"
WHITE = "FFFFFF"
YELLOW = "FFF2C2"


def x(px: int | float) -> int:
    return int(px * EMU)


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


class Slide:
    def __init__(self, title: str = "") -> None:
        self.title = title
        self.items: list[str] = []
        self.next_id = 2

    def _id(self) -> int:
        value = self.next_id
        self.next_id += 1
        return value

    def rect(
        self,
        left: int,
        top: int,
        width: int,
        height: int,
        fill: str = WHITE,
        line: str | None = LINE,
        radius: bool = True,
    ) -> None:
        shape_id = self._id()
        geom = "roundRect" if radius else "rect"
        ln = (
            f'<a:ln w="9525"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln>'
            if line
            else '<a:ln><a:noFill/></a:ln>'
        )
        self.items.append(
            f"""
            <p:sp>
              <p:nvSpPr><p:cNvPr id="{shape_id}" name="Shape {shape_id}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
              <p:spPr>
                <a:xfrm><a:off x="{x(left)}" y="{x(top)}"/><a:ext cx="{x(width)}" cy="{x(height)}"/></a:xfrm>
                <a:prstGeom prst="{geom}"><a:avLst/></a:prstGeom>
                <a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>
                {ln}
              </p:spPr>
              <p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="en-US"/></a:p></p:txBody>
            </p:sp>
            """
        )

    def line(self, left: int, top: int, width: int, color: str = LINE, weight: int = 2) -> None:
        shape_id = self._id()
        self.items.append(
            f"""
            <p:cxnSp>
              <p:nvCxnSpPr><p:cNvPr id="{shape_id}" name="Line {shape_id}"/><p:cNvCxnSpPr/><p:nvPr/></p:nvCxnSpPr>
              <p:spPr>
                <a:xfrm><a:off x="{x(left)}" y="{x(top)}"/><a:ext cx="{x(width)}" cy="0"/></a:xfrm>
                <a:prstGeom prst="line"><a:avLst/></a:prstGeom>
                <a:ln w="{weight * 9525}"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill></a:ln>
              </p:spPr>
            </p:cxnSp>
            """
        )

    def text(
        self,
        left: int,
        top: int,
        width: int,
        height: int,
        lines: str | list[str],
        size: int = 22,
        color: str = INK,
        bold: bool = False,
        fill: str | None = None,
        align: str = "l",
        valign: str = "top",
    ) -> None:
        shape_id = self._id()
        paragraphs = lines if isinstance(lines, list) else [lines]
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
        bold_xml = ' b="1"' if bold else ""
        p_xml = []
        for idx, paragraph in enumerate(paragraphs):
            text = esc(paragraph)
            p_xml.append(
                f"""
                <a:p>
                  <a:pPr algn="{align}"/>
                  <a:r><a:rPr lang="en-US" sz="{size * 100}"{bold_xml}>
                    <a:solidFill><a:srgbClr val="{color}"/></a:solidFill>
                    <a:latin typeface="Aptos"/>
                  </a:rPr><a:t>{text}</a:t></a:r>
                </a:p>
                """
            )
            if idx == len(paragraphs) - 1:
                pass
        self.items.append(
            f"""
            <p:sp>
              <p:nvSpPr><p:cNvPr id="{shape_id}" name="Text {shape_id}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>
              <p:spPr>
                <a:xfrm><a:off x="{x(left)}" y="{x(top)}"/><a:ext cx="{x(width)}" cy="{x(height)}"/></a:xfrm>
                <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
                {fill_xml}
                <a:ln><a:noFill/></a:ln>
              </p:spPr>
              <p:txBody>
                <a:bodyPr wrap="square" anchor="{valign}"><a:spAutoFit/></a:bodyPr><a:lstStyle/>
                {''.join(p_xml)}
              </p:txBody>
            </p:sp>
            """
        )

    def pill(self, left: int, top: int, width: int, text: str, fill: str = BLUE_PALE, color: str = BLUE_DARK) -> None:
        self.rect(left, top, width, 34, fill=fill, line=None)
        self.text(left + 8, top + 6, width - 16, 24, text, size=12, color=color, bold=True, align="c")

    def title_block(self, title: str, subtitle: str | None = None) -> None:
        self.text(54, 38, 760, 46, title, size=28, color=BLUE_DARK, bold=True)
        if subtitle:
            self.text(56, 84, 760, 28, subtitle, size=13, color=MUTED)
        self.line(54, 123, 1172, BLUE, 3)

    def xml(self, index: int) -> str:
        return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
       xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
       xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld>
    <p:bg><p:bgPr><a:solidFill><a:srgbClr val="F7FBFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
      {''.join(self.items)}
    </p:spTree>
  </p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sld>"""


def bullet_card(slide: Slide, left: int, top: int, width: int, title: str, bullets: list[str], accent: str = BLUE) -> None:
    height = 66 + len(bullets) * 42
    slide.rect(left, top, width, height, fill=WHITE, line=LINE)
    slide.rect(left, top, 8, height, fill=accent, line=None, radius=False)
    slide.text(left + 22, top + 16, width - 40, 28, title, size=17, color=BLUE_DARK, bold=True)
    y = top + 54
    for item in bullets:
        slide.text(left + 28, y, width - 54, 34, f"• {item}", size=13, color=INK)
        y += 40


def metric(slide: Slide, left: int, top: int, label: str, value: str, fill: str = BLUE_PALE) -> None:
    slide.rect(left, top, 188, 112, fill=fill, line=LINE)
    slide.text(left + 16, top + 16, 150, 24, label, size=12, color=MUTED, bold=True)
    slide.text(left + 16, top + 44, 145, 44, value, size=30, color=BLUE_DARK, bold=True)


def make_deck() -> list[Slide]:
    slides: list[Slide] = []

    s = Slide()
    s.rect(0, 0, 1280, 720, fill=BLUE_DARK, line=None, radius=False)
    s.rect(760, 0, 520, 720, fill=BLUE, line=None, radius=False)
    s.rect(815, 84, 360, 112, fill="FFFFFF22", line="5AADE8")
    s.rect(860, 238, 300, 112, fill="FFFFFF22", line="5AADE8")
    s.rect(790, 392, 378, 112, fill="FFFFFF22", line="5AADE8")
    s.pill(72, 70, 240, "Asteron Triage POC", fill="DFF0FF", color=BLUE_DARK)
    s.text(72, 150, 650, 120, "From Idea to Fruition", size=44, color=WHITE, bold=True)
    s.text(76, 276, 610, 82, "How a social media response triage concept became a runnable workflow, UI, AI reviewer, and Google Sheets handoff.", size=20, color="DFF0FF")
    s.text(76, 610, 690, 38, "Built with Codex as the implementation agent", size=18, color=WHITE, bold=True)
    s.text(820, 110, 300, 44, "Idea", size=22, color=WHITE, bold=True, align="c")
    s.text(878, 264, 260, 44, "Build", size=22, color=WHITE, bold=True, align="c")
    s.text(846, 418, 300, 44, "Working POC", size=22, color=WHITE, bold=True, align="c")
    slides.append(s)

    s = Slide()
    s.title_block("The Starting Idea", "A safe automation workflow for regulated social response.")
    bullet_card(s, 58, 162, 530, "Original ask", [
        "Analyze synthetic social posts.",
        "Classify each post by topic and risk.",
        "Match safe posts to pre-approved responses.",
        "Route risky or unknown posts to human escalation.",
    ])
    bullet_card(s, 648, 162, 530, "Core value proposition", [
        "Reduce manual review workload.",
        "Improve response speed.",
        "Standardize approved messaging.",
        "Keep humans in the loop for sensitive cases.",
    ], accent=GREEN)
    s.text(72, 610, 1080, 42, "Codex converted the written spec into a runnable app with data ingestion, routing logic, files, logs, UI, AI checks, and handoff exports.", size=18, color=BLUE_DARK, bold=True, fill=BLUE_PALE)
    slides.append(s)

    s = Slide()
    s.title_block("Prompt Timeline", "The project evolved through practical build requests.")
    prompts = [
        ("Spec", "Create a social media response triage agent POC from synthetic posts and approved responses."),
        ("Workflow", "Explain step by step how it works, what we do, and what output it creates."),
        ("UI", "Make the UI good, blue and white, user-friendly, with login and decision detail."),
        ("AI", "Use Groq reasonably, add a double-checking agent, and keep deterministic fallbacks."),
        ("Tavily", "Use Tavily for background context and escalation suggestions."),
        ("Sheets", "Make Google Sheets work for any Google account and explain handoff."),
        ("Polish", "Improve personalized responses, analytics, chatbot, and reviewer experience."),
    ]
    y = 150
    for i, (label, text) in enumerate(prompts, start=1):
        s.rect(62, y, 110, 42, fill=BLUE if i % 2 else CYAN, line=None)
        s.text(80, y + 10, 76, 20, label, size=13, color=WHITE, bold=True, align="c")
        s.text(196, y + 6, 950, 36, text, size=15, color=INK)
        s.line(170, y + 21, 20, LINE, 2)
        y += 70
    slides.append(s)

    s = Slide()
    s.title_block("What Codex Built", "A complete local POC rather than a static mockup.")
    modules = [
        ("Data + rules", "JSON loader, normalization, classifier, response bank"),
        ("Routing engine", "Sprinklr-style platform folders and escalation folder"),
        ("AI reasoning", "Groq reasoner/checker with key fallback and Tavily context"),
        ("Reviewer UI", "Login, run controls, queue, filters, detail panel, analytics"),
        ("Help GPT", "Context-aware chat over selected post and conversation history"),
        ("Sheets sync", "Apps Script Web App connector and CSV pack fallback"),
    ]
    positions = [(70, 164), (470, 164), (870, 164), (70, 382), (470, 382), (870, 382)]
    for (title, body), (left, top) in zip(modules, positions):
        s.rect(left, top, 330, 150, fill=WHITE, line=LINE)
        s.text(left + 20, top + 22, 280, 26, title, size=18, color=BLUE_DARK, bold=True)
        s.text(left + 20, top + 62, 282, 58, body, size=14, color=MUTED)
    slides.append(s)

    s = Slide()
    s.title_block("Workflow Architecture", "Every post moves through explainable gates.")
    boxes = [
        ("Input", "Synthetic JSON posts"),
        ("Classify", "Topic, confidence, safety flags"),
        ("Match", "Approved response bank"),
        ("Route", "Safe queue or escalation"),
        ("Output", "Files, UI, Sheet tabs"),
    ]
    left = 56
    for idx, (title, body) in enumerate(boxes):
        s.rect(left, 260, 196, 126, fill=WHITE, line=LINE)
        s.text(left + 18, 282, 160, 26, title, size=18, color=BLUE_DARK, bold=True, align="c")
        s.text(left + 18, 324, 160, 38, body, size=13, color=MUTED, align="c")
        if idx < len(boxes) - 1:
            s.text(left + 205, 302, 36, 40, "→", size=30, color=BLUE, bold=True, align="c")
        left += 244
    s.rect(92, 468, 1096, 78, fill=BLUE_PALE, line=LINE)
    s.text(118, 490, 1046, 30, "Safety rule: adverse events, harm, legal threats, ambiguity, unknowns, and missing templates always escalate.", size=18, color=BLUE_DARK, bold=True, align="c")
    slides.append(s)

    s = Slide()
    s.title_block("The Agent Brain", "Smart where useful, deterministic where necessary.")
    bullet_card(s, 60, 156, 360, "Rules first", [
        "Fast local classification.",
        "Safety flags before response matching.",
        "No key needed for baseline demo.",
    ], accent=BLUE)
    bullet_card(s, 460, 156, 360, "Groq review", [
        "Reviews risky and low-confidence cases.",
        "Reasoner and checker can use separate keys.",
        "Fallback keys/models keep demo robust.",
    ], accent=CYAN)
    bullet_card(s, 860, 156, 360, "Tavily context", [
        "Generic compliance queries.",
        "No raw post text sent to search.",
        "Escalations receive context and suggestions.",
    ], accent=GREEN)
    s.rect(220, 548, 840, 66, fill=YELLOW, line=None)
    s.text(244, 568, 792, 30, "AI cannot bypass escalation. Any safety concern keeps the decision in human review.", size=18, color=INK, bold=True, align="c")
    slides.append(s)

    s = Slide()
    s.title_block("Reviewer Experience", "The UI became the command center for the POC.")
    bullet_card(s, 60, 152, 350, "Run queue", [
        "Default data or uploaded JSON/DOCX.",
        "Use Groq review toggle.",
        "Reset folders before each run.",
    ])
    bullet_card(s, 464, 152, 350, "Decision detail", [
        "Original post and matched response.",
        "Routing reason and next action.",
        "AI/Tavily audit trail.",
    ], accent=CYAN)
    bullet_card(s, 868, 152, 350, "Need help?", [
        "Chatbot understands selected post.",
        "Uses conversation history.",
        "Can suggest what to say next.",
    ], accent=GREEN)
    s.rect(72, 548, 1134, 74, fill=BLUE_DARK, line=None)
    s.text(98, 568, 1080, 34, "Codex iterated on the UI from a simple dashboard into a reviewer-focused workflow with analytics, filters, and escalation playbooks.", size=18, color=WHITE, bold=True, align="c")
    slides.append(s)

    s = Slide()
    s.title_block("Google Sheets Handoff", "Portable handoff without Google Cloud setup.")
    s.rect(70, 160, 310, 330, fill=WHITE, line=LINE)
    s.text(96, 190, 250, 28, "1. Copy Script", size=20, color=BLUE_DARK, bold=True)
    s.text(96, 238, 240, 90, "The app exposes the bundled Apps Script code from `google_sheets_server.py`.", size=15, color=MUTED)
    s.rect(486, 160, 310, 330, fill=WHITE, line=LINE)
    s.text(512, 190, 250, 28, "2. Deploy Web App", size=20, color=BLUE_DARK, bold=True)
    s.text(512, 238, 240, 90, "The reviewer deploys it at script.google.com under their own Google account.", size=15, color=MUTED)
    s.rect(902, 160, 310, 330, fill=WHITE, line=LINE)
    s.text(928, 190, 250, 28, "3. Auto Sync", size=20, color=BLUE_DARK, bold=True)
    s.text(928, 238, 240, 90, "Every triage run writes the six reviewer tabs into that account's Sheet.", size=15, color=MUTED)
    s.text(396, 276, 70, 46, "→", size=34, color=BLUE, bold=True)
    s.text(812, 276, 70, 46, "→", size=34, color=BLUE, bold=True)
    s.text(96, 560, 1088, 36, "No shared private Sheet, no OAuth client ID, no service account. Each recipient can make it work in their own browser/account.", size=18, color=BLUE_DARK, bold=True, align="c", fill=BLUE_PALE)
    slides.append(s)

    s = Slide()
    s.title_block("What the Demo Produces", "A working batch plus analytics.")
    metric(s, 72, 158, "Total posts", "50")
    metric(s, 318, 158, "Safe queue", "39")
    metric(s, 564, 158, "Escalated", "11", fill=RED_PALE)
    metric(s, 810, 158, "Groq reviews", "22/22")
    s.rect(72, 336, 1050, 180, fill=WHITE, line=LINE)
    s.text(100, 358, 960, 28, "Output artifacts", size=20, color=BLUE_DARK, bold=True)
    s.text(106, 408, 940, 72, [
        "• Platform folders: output/X, output/Facebook, output/Instagram, output/Reddit",
        "• Escalation folder for safety cases and high-risk ambiguity",
        "• Google Sheet tabs: Reviewer View, Triage Queue, Escalation Advice, Analytics, Approved Answers, Company Context",
    ], size=15, color=INK)
    slides.append(s)

    s = Slide()
    s.title_block("Prompt Log, Part 1", "Key user requests that shaped the build. API keys are intentionally redacted.")
    prompt_lines = [
        "“Social Media Response Triage Agent (POC)” with JSON posts, classification, response matching, routing, output, and logs.",
        "“Tell me step by step how it works and what we do and output, and make the UI really good.”",
        "“Make the UI keys and make it good, good data analytics, and make the agent really good.”",
        "“Add Groq key [redacted] and Tavily key [redacted] to make it stronger.”",
        "“Use Tavily for making sure it has background context, and use it for escalated ones.”",
        "“Make it also blue and white theme.”",
    ]
    y = 156
    for line in prompt_lines:
        s.rect(66, y, 1110, 58, fill=WHITE, line=LINE)
        s.text(92, y + 13, 1040, 24, line, size=14, color=INK)
        y += 70
    slides.append(s)

    s = Slide()
    s.title_block("Prompt Log, Part 2", "Later prompts moved the POC from functional to demo-ready.")
    prompt_lines = [
        "“Make sure Tavily is used in the AI reasoning.”",
        "“Make the UI overhaul, user friendly, stronger and smarter internally.”",
        "“Add login testing/testing101, Google account setup, default/upload JSON, run triage.”",
        "“Do not write truncated text in the Sheet; write the full thing.”",
        "“Add a Need help? chatbot like health answers, ask why post ID, tell me more, what can I say.”",
        "“Make better responses and personable: thank you for taking the time to post.”",
        "“Make Google Sheet work for any Google account.”",
    ]
    y = 140
    for line in prompt_lines:
        s.rect(66, y, 1110, 52, fill=WHITE, line=LINE)
        s.text(92, y + 11, 1040, 22, line, size=13, color=INK)
        y += 62
    slides.append(s)

    s = Slide()
    s.title_block("How to Give It to Someone Else", "The handoff is simple and repeatable.")
    bullet_card(s, 70, 150, 350, "Send", [
        "The project folder or zip.",
        ".env.example, not .env.",
        "README.md and SETUP.md.",
    ], accent=BLUE)
    bullet_card(s, 466, 150, 350, "They run", [
        "pip3 install -r requirements.txt",
        "python3 app.py --serve",
        "Open http://127.0.0.1:8000",
    ], accent=CYAN)
    bullet_card(s, 862, 150, 350, "They connect", [
        "Add their own Groq/Tavily keys if wanted.",
        "Deploy the Apps Script once.",
        "Run triage and open the Sheet.",
    ], accent=GREEN)
    s.rect(190, 570, 900, 50, fill=RED_PALE, line=None)
    s.text(210, 585, 860, 22, "Do not share `.env` or `.google_sheet_state.json`; those are machine/account-specific.", size=15, color=RED, bold=True, align="c")
    slides.append(s)

    s = Slide()
    s.title_block("From Concept to Fruition", "What Codex did.")
    s.text(80, 158, 1040, 86, "Codex acted as the implementation agent: reading the repo, editing code, running checks, restarting the server, testing integrations, and iterating based on your feedback.", size=24, color=BLUE_DARK, bold=True)
    bullet_card(s, 80, 300, 500, "Fruition", [
        "Runnable local web app.",
        "Safe routing agent.",
        "AI-assisted review with fallbacks.",
        "Analytics and reviewer details.",
        "Portable Google Sheets handoff.",
    ], accent=BLUE)
    bullet_card(s, 660, 300, 500, "Demo close", [
        "Show input JSON.",
        "Run triage.",
        "Open decision detail.",
        "Ask Help GPT about a post.",
        "Sync or export the reviewer Sheet.",
    ], accent=GREEN)
    s.text(80, 642, 1060, 24, "One-line summary: an idea became a working regulated social response triage POC.", size=17, color=INK, bold=True, align="c")
    slides.append(s)

    return slides


def content_types(slide_count: int) -> str:
    overrides = [
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
        '<Override PartName="/ppt/tableStyles.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"/>',
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
    ]
    for i in range(1, slide_count + 1):
        overrides.append(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  {''.join(overrides)}
</Types>"""


def presentation_xml(slide_count: int) -> str:
    ids = "\n".join(
        f'<p:sldId id="{255 + i}" r:id="rId{i}"/>' for i in range(1, slide_count + 1)
    )
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
 xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId{slide_count + 1}"/></p:sldMasterIdLst>
  <p:sldIdLst>{ids}</p:sldIdLst>
  <p:sldSz cx="{SLIDE_W}" cy="{SLIDE_H}" type="wide"/>
  <p:notesSz cx="6858000" cy="9144000"/>
  <p:defaultTextStyle/>
</p:presentation>"""


def presentation_rels(slide_count: int) -> str:
    rels = []
    for i in range(1, slide_count + 1):
        rels.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>')
    rels.append(f'<Relationship Id="rId{slide_count + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>')
    rels.append(f'<Relationship Id="rId{slide_count + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>')
    rels.append(f'<Relationship Id="rId{slide_count + 3}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/tableStyles" Target="tableStyles.xml"/>')
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{''.join(rels)}</Relationships>"""


def slide_rels() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
</Relationships>"""


def minimal_master() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld>
  <p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
  <p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
  <p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles>
</p:sldMaster>"""


def minimal_layout() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">
  <p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sldLayout>"""


def theme_xml() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Asteron">
  <a:themeElements>
    <a:clrScheme name="Asteron Blue">
      <a:dk1><a:srgbClr val="{INK}"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
      <a:dk2><a:srgbClr val="{BLUE_DARK}"/></a:dk2><a:lt2><a:srgbClr val="{BLUE_PALE}"/></a:lt2>
      <a:accent1><a:srgbClr val="{BLUE}"/></a:accent1><a:accent2><a:srgbClr val="{CYAN}"/></a:accent2>
      <a:accent3><a:srgbClr val="{GREEN}"/></a:accent3><a:accent4><a:srgbClr val="{RED}"/></a:accent4>
      <a:accent5><a:srgbClr val="6EA8FE"/></a:accent5><a:accent6><a:srgbClr val="94A3B8"/></a:accent6>
      <a:hlink><a:srgbClr val="{BLUE}"/></a:hlink><a:folHlink><a:srgbClr val="{BLUE_DARK}"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="Aptos"><a:majorFont><a:latin typeface="Aptos Display"/></a:majorFont><a:minorFont><a:latin typeface="Aptos"/></a:minorFont></a:fontScheme>
    <a:fmtScheme name="Asteron"><a:fillStyleLst><a:solidFill><a:schemeClr val="accent1"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="accent1"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="lt1"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>
  </a:themeElements>
</a:theme>"""


def write_deck() -> None:
    slides = make_deck()
    now = datetime.now(timezone.utc).isoformat()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types(len(slides)))
        z.writestr("_rels/.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/><Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/></Relationships>""")
        z.writestr("docProps/core.xml", f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>From Idea to Fruition</dc:title><dc:subject>Asteron Social Media Triage POC</dc:subject><dc:creator>Codex</dc:creator><cp:lastModifiedBy>Codex</cp:lastModifiedBy><dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>""")
        z.writestr("docProps/app.xml", f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"><Application>Codex</Application><PresentationFormat>On-screen Show (16:9)</PresentationFormat><Slides>{len(slides)}</Slides><Company>Asteron Demo</Company></Properties>""")
        z.writestr("ppt/presentation.xml", presentation_xml(len(slides)))
        z.writestr("ppt/_rels/presentation.xml.rels", presentation_rels(len(slides)))
        z.writestr("ppt/slideMasters/slideMaster1.xml", minimal_master())
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/></Relationships>""")
        z.writestr("ppt/slideLayouts/slideLayout1.xml", minimal_layout())
        z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>""")
        z.writestr("ppt/theme/theme1.xml", theme_xml())
        z.writestr("ppt/tableStyles.xml", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><a:tblStyleLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" def="{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"/>""")
        for i, slide in enumerate(slides, start=1):
            z.writestr(f"ppt/slides/slide{i}.xml", slide.xml(i))
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", slide_rels())
    print(OUT)


if __name__ == "__main__":
    write_deck()
