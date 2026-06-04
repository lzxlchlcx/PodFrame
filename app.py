import argparse
from pathlib import Path

from dotenv import load_dotenv

from podframe.pipeline import PipelineConfig, _output_dir_name, run, run_from_cache

load_dotenv()


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for one PodFrame v0.1 run."""
    parser = argparse.ArgumentParser(description="PodFrame v0.1 CLI Demo")
    parser.add_argument("url", nargs="?", default=None, help="Bilibili video URL (omit when --from-cache is set)")
    parser.add_argument("--from-cache", metavar="BVID", default=None, help="Reuse cached raw/ + frames/ for this BVID; skip network stages")
    parser.add_argument("--output-dir", default="data/outputs", help="Directory for generated outputs")
    parser.add_argument("--videos-dir", default="data/videos", help="Directory for downloaded videos")
    parser.add_argument("--segment-seconds", type=int, default=90, help="Segment window size in seconds")
    parser.add_argument("--llm-provider", default="openai", help="LLM provider used for segment generation")
    parser.add_argument("--cookies", default=None, help="Bilibili cookie string for authenticated requests")
    parser.add_argument("--cookie-file", default=Path("SESSDATA="), help="Netscape-format cookie file (default: ./SESSDATA=)")
    parser.add_argument("--browser", default=None, help="Browser to read cookies from (brave/chrome/edge/firefox/safari/chromium/opera/vivaldi/doubao/zspace)")
    parser.add_argument("--refresh-cookies", dest="refresh_cookies", action="store_true", default=True, help="Re-dump cookies from browser to --cookie-file before each run (default: on)")
    parser.add_argument("--no-refresh-cookies", dest="refresh_cookies", action="store_false", help="Skip the pre-run cookie refresh")
    parser.add_argument("--quality", default="low", choices=["best", "low"], help="Video quality: 'best' for highest available, 'low' for minimum (default)")
    return parser.parse_args()


def main() -> int:
    """Run the CLI command and print generated output paths."""
    args = parse_args()
    if (args.url and args.from_cache) or (not args.url and not args.from_cache):
        raise SystemExit("error: provide exactly one of <url> or --from-cache <BVID>")

    config = PipelineConfig(
        output_dir=Path(args.output_dir),
        videos_dir=Path(args.videos_dir),
        segment_seconds=args.segment_seconds,
        llm_provider=args.llm_provider,
        cookies=args.cookies,
        cookie_file=Path(args.cookie_file) if args.cookie_file else None,
        browser=args.browser,
        quality=args.quality,
        refresh_cookies=args.refresh_cookies,
    )

    if args.from_cache:
        result = run_from_cache(args.from_cache, config)
    else:
        result = run(args.url, config)
    output_dir = config.output_dir / _output_dir_name(result.video.bvid, result.video.title)

    print("PodFrame v0.1 completed.")
    print(f"Video: {result.video.title}")
    print(f"BVID: {result.video.bvid}")
    print(f"Segments: {len(result.segments)}")
    print("Generated:")
    print(f"- {output_dir / 'result.json'}")
    print(f"- {output_dir / 'index.html'}")
    print(f"- {output_dir / 'frames'}")
    print(f"- {output_dir / 'segments_plan.json'}")
    print(f"- {output_dir / 'segments_content.json'}")
    print(f"- {output_dir / 'raw' / 'transcript.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
