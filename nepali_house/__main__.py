"""python -m nepali_house examples/south_facing_mixed.yaml -o out"""
import argparse
import shutil
import sys
from pathlib import Path

from .orchestrator import BriefError, Orchestrator, load_brief
from .report import write_report, render_png, render_snapshots
from .output_paths import owner_output_dir, project_stem


def main(argv=None):
    ap = argparse.ArgumentParser(description="Multi-agent Nepali house plan generator")
    ap.add_argument("brief", help="brief YAML file (or a .txt description with --llm)")
    ap.add_argument("-o", "--out", default="out")
    ap.add_argument("--llm", action="store_true", help="parse a free-text brief with Claude (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--png", action="store_true", help="also render PNG previews")
    ap.add_argument("--etabs", nargs="?", const="auto", default=None, metavar="ETABS.exe",
                    help="also build the model in ETABS through the ETABS API and save <name>.EDB; give the path of "
                         "ETABS.exe or its folder (default: the newest ETABS installed)")
    ap.add_argument("--etabs-attach", action="store_true", help="use the ETABS that is already open")
    ap.add_argument("--etabs-run", action="store_true", help="run the analysis after building the ETABS model")
    ap.add_argument("--etabs-design", action=argparse.BooleanOptionalAction, default=None,
                    help="analyse and iterate RC member sizes when building ETABS, enabled by default")
    ap.add_argument("--etabs-load-standard", choices=("IS875", "NBC103"), default="IS875",
                    help="ETABS gravity live-load basis: IS 875 (Part 2):1987 or project NBC 103")
    a = ap.parse_args(argv)
    if a.llm:
        from .agents.brief_llm import BriefAgent
        brief = BriefAgent().run(Path(a.brief).read_text(encoding="utf-8"))
    else:
        try:
            brief = load_brief(a.brief)
        except BriefError as ex:
            print(ex)
            return 1
    orch = Orchestrator(brief)
    b = orch.run()
    output_dir = owner_output_dir(b.brief, a.out)
    source = Path(a.brief)
    saved_input = output_dir / f"{project_stem(b.brief)}_input{source.suffix}"
    if source.resolve() != saved_input.resolve():
        shutil.copyfile(source, saved_input)
    for line in b.log:
        print(line)
    rep = write_report(b, orch, output_dir)
    if orch.changes:
        print("\nChanges made to fit your plot:\n" + "\n".join(f"  - {m}" for m in orch.changes))
    if not b.rooms or b.buildable is None or any(r.rect is None for r in b.rooms):
        print(f"\nNo valid layout yet - nothing drawn. What you can change:\n"
              + "\n".join(f"  - {m}" for m in orch.advice(b)) + f"\nFull details: {rep}")
        return 1
    dxf = orch.draw(b, output_dir)
    for p in render_snapshots(b, dxf):
        print(f"Snapshot: {p}")
    from .agents.etabs import ETABSError, find_etabs_installs, resolve_etabs_exe
    if a.etabs or a.etabs_attach or a.etabs_design is True or find_etabs_installs():
        try:
            exe = None if a.etabs_attach else resolve_etabs_exe(None if a.etabs == "auto" else a.etabs)
            print(f"Building the ETABS model{' in the open ETABS' if a.etabs_attach else f' with {exe}'} ...")
            s = orch.build_etabs(b, output_dir, exe=exe, attach=a.etabs_attach, run=a.etabs_run,
                                 load_standard=a.etabs_load_standard, design=a.etabs_design is not False)
            revision = s.get("layout_revision") or {}
            if revision.get("final_column_m", 0) > revision.get("initial_column_m", 0):
                for p in render_snapshots(b, dxf):
                    print(f"Updated snapshot: {p}")
            print(f"ETABS model: {s['path']}")
            if s.get("rc_design"):
                print(f"RC screening: {s['rc_design']['status']}. Report: {s['rc_design']['report']}")
                if s["rc_design"]["status"] != "screen_complete_engineer_review_required":
                    return 1
        except ETABSError as ex:
            print(f"ETABS model not built: {ex}")
            return 1
    else:
        print("ETABS was not found. Install ETABS or specify its location with --etabs to create the model.")
    if b.errors():
        print("\nDrawn, but some rules are not met. What you can change:\n"
              + "\n".join(f"  - {m}" for m in orch.advice(b)))
    print(f"\nDXF: {dxf}\nReport: {rep}")
    if getattr(b, "rc_package", None):
        print(f"Calculations: {b.rc_package['tex']}\nPDF: {b.rc_package['pdf']}")
        if b.rc_package.get("details_dxf"):
            print(f"Foundation and staircase drawings: {b.rc_package['details_dxf']}")
        if not b.rc_package["latex_compiled"]:
            print("PDF used the fallback renderer because LaTeX compilation was unavailable.")
    if a.png:
        for p in render_png(dxf, output_dir):
            print(f"PNG: {p}")
    return 1 if b.errors() else 0


if __name__ == "__main__":
    sys.exit(main())
