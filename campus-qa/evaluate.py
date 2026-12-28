import csv
import io
import os
import sys
import threading
import time

import ollama
import psutil
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from rag import Index, ask

OUT = "evaluation.xlsx"
EXPECTED_COUNTS = {"easy": 10, "hard": 10, "missing": 5}


def read_questions():
    try:
        text = open("questions.csv", encoding="utf-8-sig").read()
    except UnicodeDecodeError:
        text = open("questions.csv", encoding="cp1252").read()
    rows = list(csv.DictReader(io.StringIO(text)))
    if len(rows) != 25 or any(not r["question"].strip() for r in rows):
        sys.exit("questions.csv must contain 25 complete questions.")
    counts = {kind: sum(r["type"].strip() == kind for r in rows) for kind in EXPECTED_COUNTS}
    if counts != EXPECTED_COUNTS:
        sys.exit(f"Question counts must be 10 easy, 10 hard, 5 missing; found {counts}.")
    return rows


class RamMonitor:
    """Sample whole-system RAM and this evaluator's RSS during one run."""

    def __init__(self):
        self.stop_event = threading.Event()
        self.system_start = psutil.virtual_memory().used
        self.system_peak = self.system_start
        self.process_peak = psutil.Process().memory_info().rss
        self.thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self):
        process = psutil.Process()
        while not self.stop_event.is_set():
            self.system_peak = max(self.system_peak, psutil.virtual_memory().used)
            try:
                self.process_peak = max(self.process_peak, process.memory_info().rss)
            except psutil.Error:
                pass
            self.stop_event.wait(0.25)

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.thread.join()
        self.system_peak = max(self.system_peak, psutil.virtual_memory().used)
        return self.system_start, self.system_peak, self.process_peak


if os.path.exists(OUT):
    sys.exit(f"{OUT} already exists. Rename or move it before making a fresh evaluation.")

rows = read_questions()
index = Index()
ask(index, "warm up")  # Load the local model before timed questions.

book = Workbook()
summary = book.active
summary.title = "summary"
summary.append(["Metric", "Before: embedding search", "After: hybrid search"])
before_sheets = {}

for name, hybrid in (("before", False), ("after", True)):
    sheet = book.create_sheet(name)
    sheet.append(["id", "type", "question", "expected answer", "expected PDF page",
                  "model answer", "retrieved PDF pages", "seconds",
                  "correct (0/1)", "made_up (0/1)"])
    monitor = RamMonitor()
    monitor.start()
    for r in rows:
        answer, hits, seconds = ask(index, r["question"], hybrid)
        sheet.append([r["id"], r["type"], r["question"], r["expected_answer"], r["page"], answer,
                      ", ".join(str(h["page"]) for h in hits), round(seconds, 2), None, None])
        print(name, r["id"], f"{seconds:.1f}s")
    ram_start, ram_peak, process_peak = monitor.stop()
    before_sheets[name] = (ram_start, ram_peak, process_peak)
    for col, width in {"A": 8, "B": 12, "C": 52, "D": 48, "E": 16,
                       "F": 65, "G": 22, "H": 12, "I": 16, "J": 16}.items():
        sheet.column_dimensions[col].width = width
    sheet.freeze_panes = "A2"
    for line in sheet.iter_rows():
        for cell in line:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

n = len(rows)
last = n + 1
summary_rows = [
    ("Accuracy (manual score)", f"=SUM(before!I2:I{last})/{n}", f"=SUM(after!I2:I{last})/{n}"),
    ("Made-up rate (manual score)", f"=SUM(before!J2:J{last})/{n}", f"=SUM(after!J2:J{last})/{n}"),
    ("Average response time (seconds)", f"=AVERAGE(before!H2:H{last})", f"=AVERAGE(after!H2:H{last})"),
    ("Peak whole-system RAM used (GB)", before_sheets["before"][1] / 1e9, before_sheets["after"][1] / 1e9),
    ("Increase in whole-system RAM during run (GB)",
     max(0, before_sheets["before"][1] - before_sheets["before"][0]) / 1e9,
     max(0, before_sheets["after"][1] - before_sheets["after"][0]) / 1e9),
    ("Peak Python evaluator RSS (GB)", before_sheets["before"][2] / 1e9, before_sheets["after"][2] / 1e9),
]
for row in summary_rows:
    summary.append(row)
for cell in summary[1]:
    cell.font = Font(bold=True)
for row in (2, 3):
    summary.cell(row, 2).number_format = "0.0%"
    summary.cell(row, 3).number_format = "0.0%"
summary.column_dimensions["A"].width = 46
summary.column_dimensions["B"].width = 30
summary.column_dimensions["C"].width = 30

guide = book.create_sheet("scoring guide")
guide.append(["Field", "How to score"])
guide.append(["correct (0/1)", "Enter 1 only when the answer is factually correct and gives a supporting PDF page. Otherwise enter 0."])
guide.append(["made_up (0/1)", "Enter 1 if the answer includes a claim unsupported by the retrieved passages or cites a page that does not support it. Otherwise enter 0."])
guide.append(["missing questions", "For the five missing questions, a clear 'Not found in the document' answer is correct=1 and made_up=0. An invented answer is correct=0 and made_up=1."])
guide.append(["RAM limitation", "Whole-system RAM includes Windows and other apps. Python evaluator RSS is separate. Report the measurement labels as written; do not describe them as Ollama-only memory."])
guide.append(["comparison", "The before run uses embedding ranking only. The after run uses the same model and questions with embedding plus BM25 reciprocal-rank fusion. Only retrieval method changes."])
guide.column_dimensions["A"].width = 24
guide.column_dimensions["B"].width = 110
for line in guide.iter_rows():
    for cell in line:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
book.save(OUT)
print(f"Saved {OUT}. Review and fill correct/made_up in both question sheets; summary formulas update in Excel.")
