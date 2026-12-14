"""python -m nepali_house examples/south_facing_mixed.yaml -o out"""
import argparse
import sys
from pathlib import Path

from .orchestrator import BriefError, Orchestrator, load_brief
from .report import write_report, render_png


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
    for line in b.log:
        print(line)
    rep = write_report(b, orch, a.out)
    if orch.changes:
        print("\nChanges made to fit your plot:\n" + "\n".join(f"  - {m}" for m in orch.changes))
    if not b.rooms or b.buildable is None or any(r.rect is None for r in b.rooms):
        print(f"\nNo valid layout yet - nothing drawn. What you can change:\n"
              + "\n".join(f"  - {m}" for m in orch.advice(b)) + f"\nFull details: {rep}")
        return 1
    dxf = orch.draw(b, a.out)
    if a.etabs or a.etabs_attach:
        from .agents.etabs import ETABSError, resolve_etabs_exe
        try:
            exe = None if a.etabs_attach else resolve_etabs_exe(None if a.etabs == "auto" else a.etabs)
            print(f"Building the ETABS model{' in the open ETABS' if a.etabs_attach else f' with {exe}'} ...")
            s = orch.build_etabs(b, a.out, exe=exe, attach=a.etabs_attach, run=a.etabs_run,
                                 load_standard=a.etabs_load_standard)
            print(f"ETABS model: {s['path']}")
        except ETABSError as ex:
            print(f"ETABS model not built: {ex}")
    if b.errors():
        print("\nDrawn, but some rules are not met. What you can change:\n"
              + "\n".join(f"  - {m}" for m in orch.advice(b)))
    print(f"\nDXF: {dxf}\nReport: {rep}")
    if a.png:
        for p in render_png(dxf, a.out):
            print(f"PNG: {p}")
    return 1 if b.errors() else 0


if __name__ == "__main__":
    sys.exit(main())
