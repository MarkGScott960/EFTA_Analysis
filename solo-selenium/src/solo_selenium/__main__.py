"""Command line entry point: python -m solo_selenium <command>."""
import argparse
import sys

from . import io as ssio
from .codebook import render_codebook
from .config import ConfigError, load_config
from .protected import ProtectedListError
from .runner import RunnerError, StageStop, run_stage


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m solo_selenium")
    parser.add_argument("--projectDir", default=None, help="solo-selenium folder (default: this checkout)")
    parser.add_argument("--provisional", action="store_true",
                        help="trial run: every output goes under data/provisional and does not count as a "
                             "layer table. For tests and trials only; the committed-code rule is waived")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run a stage; safe to stop and re-run")
    run.add_argument("stage")
    run.add_argument("--check", action="store_true",
                     help="recompute the stage and compare content hashes with what is on disk; writes no table")
    commands.add_parser("stages", help="list the stages")
    commands.add_parser("codebook", help="write docs/codebook.md from schemas/")
    commands.add_parser("environment-report", help="write docs/environment-report.md")
    commands.add_parser("layer0-counts", help="print files row count and sum of pageCount, read with DuckDB")
    commands.add_parser("word-pilot-report", help="write reports/word-pilot.md from the newest pilot run")
    commands.add_parser("withdrawn-pilot-report", help="write reports/withdrawn-pilot.md from the pilot table")
    commands.add_parser("objects-pilot-report", help="write reports/objects-pilot.md from the newest pilot run")
    commands.add_parser("listing-probe", help="ask the DOJ site for a few listing pages; writes reports/listing-probe.md")
    summary = commands.add_parser("layer1-summary", help="write reports/layer1-summary.md from the layer 1 tables")
    summary.add_argument("--pilot", action="store_true", help="report on the pilot tables: reports/layer1-pilot.md")
    counts = commands.add_parser("layer1-counts", help="print rows and a column sum of pages and words, read with DuckDB")
    counts.add_argument("--pilot", action="store_true")
    sample = commands.add_parser("review-sample", help="draw and freeze a review sample under data/labels/samples")
    sample.add_argument("sampleId", help="a new ID: lower-case letters, digits, hyphens")
    sample.add_argument("--perSet", type=int, default=None, help="pages per data set (default: config.yaml review.perSet)")
    sample.add_argument("--pilot", action="store_true", help="draw from the pilot tables (with --provisional)")
    review = commands.add_parser("review", help="open the review tool on a sample; this machine only")
    review.add_argument("sampleId")
    review.add_argument("--noBrowser", action="store_true", help="print the address and open nothing")
    args = parser.parse_args(argv)

    try:
        config = load_config(args.projectDir, provisional=args.provisional)
        if args.provisional:
            print(f"PROVISIONAL: outputs go under {config.dataDir} and do not count as layer tables.",
                  file=sys.stderr)
        if args.command == "stages":
            from .stages import STAGES
            for name in sorted(STAGES):
                print(name)
        elif args.command == "run":
            from .stages import STAGES
            if args.stage not in STAGES:
                print(f"Unknown stage '{args.stage}'. Stages: {', '.join(sorted(STAGES))}")
                return 2
            record = run_stage(STAGES[args.stage](), config, check=args.check)
            return record["exitCode"]
        elif args.command == "codebook":
            path = config.docsDir / "codebook.md"
            ssio.write_text_atomic(render_codebook(config.schemasDir), path, config.dataRoot)
            print(f"Wrote {path}")
        elif args.command == "environment-report":
            from .environment_report import write_environment_report
            print(f"Wrote {write_environment_report(config)}")
        elif args.command == "layer0-counts":
            from .stages.layer0_summary import layer0_counts
            rows, pages = layer0_counts(config)
            print(f"{rows} {pages}")
        elif args.command == "word-pilot-report":
            from .stages.word_pilot import write_report
            print(f"Wrote {write_report(config)}")
        elif args.command == "withdrawn-pilot-report":
            from .stages.withdrawn_pilot import write_report as write_withdrawn_report
            print(f"Wrote {write_withdrawn_report(config)}")
        elif args.command == "objects-pilot-report":
            from .stages.objects_pilot import write_report as write_objects_report
            print(f"Wrote {write_objects_report(config)}")
        elif args.command == "layer1-summary":
            from .stages.layer1_summary import write_summary as write_layer1_summary
            print(f"Wrote {write_layer1_summary(config, 'pilot' if args.pilot else 'layer1')}")
        elif args.command == "layer1-counts":
            from .stages.layer1_summary import layer1_counts
            print(" ".join(str(value) for value in layer1_counts(config, "pilot" if args.pilot else "layer1")))
        elif args.command == "review-sample":
            from .review.sample import draw_sample
            path = draw_sample(config, args.sampleId, familyName="pilot" if args.pilot else "layer1", perSet=args.perSet)
            print(f"Wrote {path}")
        elif args.command == "review":
            from .review.launch import run_review
            return run_review(config, args.sampleId, openBrowser=not args.noBrowser)
        elif args.command == "listing-probe":
            from .stages.listing_probe import run_listing_probe
            print(f"Wrote {run_listing_probe(config)}")
    except StageStop as stop:
        print(str(stop))
        return stop.exitCode
    except (ConfigError, RunnerError, FileNotFoundError, ProtectedListError) as exc:
        print(f"Stopped: {exc}")
        return 2
    except KeyboardInterrupt:
        print("Stopped by hand. Re-running continues from the parts already complete.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
