#!/usr/bin/env python3
"""
StreamAlpha - Real-Time Financial Analysis Platform

Main entry point for running the StreamAlpha system.
"""
import asyncio
import argparse
import logging
import sys
from typing import List

# Load environment variables from .env file if it exists
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("✅ Loaded environment variables from .env file")
except ImportError:
    print("ℹ️  python-dotenv not installed - using system environment variables")

# Import our modules
from config import DEFAULT_WATCHLIST
from realtime_pipeline.pipeline import run_pipeline
from streaming_processing.processing_engine_simple import run_processing_engine
from live_dashboard.simple_dashboard import run_simple_dashboard
import subprocess

def setup_logging(level: str = "INFO"):
    """Setup logging configuration"""
    numeric_level = getattr(logging, level.upper(), None)
    if not isinstance(numeric_level, int):
        raise ValueError(f"Invalid log level: {level}")

    logging.basicConfig(
        level=numeric_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler('streamalpha.log')
        ]
    )

async def run_full_system(symbols: List[str] = None):
    """Run the complete StreamAlpha system"""
    logger = logging.getLogger(__name__)
    logger.info("🚀 Starting StreamAlpha full system...")

    if symbols is None:
        symbols = DEFAULT_WATCHLIST[:3]  # Start with fewer symbols for stability

    tasks = []

    try:
        # Start pipeline first
        logger.info("📡 Starting data pipeline...")
        try:
            pipeline_task = asyncio.create_task(run_pipeline(symbols))
            tasks.append(pipeline_task)
            logger.info("✅ Pipeline started")
            await asyncio.sleep(2)  # Let pipeline initialize
        except Exception as e:
            logger.error(f"Failed to start pipeline: {e}")
            logger.info("Continuing without data pipeline...")

        # Start processing engine
        logger.info("🧠 Starting processing engine...")
        try:
            processing_task = asyncio.create_task(run_processing_engine())
            tasks.append(processing_task)
            logger.info("✅ Processing engine started")
        except Exception as e:
            logger.error(f"Failed to start processing engine: {e}")
            logger.info("Continuing without processing engine...")

        if not tasks:
            logger.error("❌ No components could be started")
            return

        logger.info(f"🎯 Full system running with {len(tasks)} components")
        logger.info("Press Ctrl+C to stop")

        # Run components concurrently
        await asyncio.gather(*tasks, return_exceptions=True)

    except KeyboardInterrupt:
        logger.info("🛑 Shutting down StreamAlpha system...")
    except Exception as e:
        logger.error(f"❌ Error in full system: {e}")
    finally:
        # Cancel any remaining tasks
        for task in tasks:
            if not task.done():
                task.cancel()

def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description="StreamAlpha - Real-Time Financial Analysis Platform")
    parser.add_argument(
        "--mode",
        choices=["full", "pipeline", "processing", "simple_dashboard", "streamlit_dashboard", "log_viewer", "demo"],
        default="full",
        help="Mode to run (default: full)"
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=DEFAULT_WATCHLIST,
        help=f"Symbols to monitor (default: {', '.join(DEFAULT_WATCHLIST)})"
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level (default: INFO)"
    )

    args = parser.parse_args()

    # Setup logging
    setup_logging(args.log_level)

    logger = logging.getLogger(__name__)
    logger.info(f"StreamAlpha starting in {args.mode} mode")
    logger.info(f"Monitoring symbols: {', '.join(args.symbols)}")

    try:
        if args.mode == "full":
            # Run complete StreamAlpha system
            asyncio.run(run_full_system(args.symbols))

        elif args.mode == "pipeline":
            # Run only data pipeline
            asyncio.run(run_pipeline(args.symbols))

        elif args.mode == "processing":
            # Run only processing engine
            asyncio.run(run_processing_engine())

        elif args.mode == "simple_dashboard":
            # Run simple dashboard (this will block)
            logger.info("Starting simple dashboard...")
            asyncio.run(run_simple_dashboard(args.symbols))

        elif args.mode == "streamlit_dashboard":
            # Run full Streamlit dashboard
            logger.info("Starting full Streamlit dashboard...")
            subprocess.run([sys.executable, "-m", "streamlit", "run", "live_dashboard/streamlit_app.py"])

        elif args.mode == "log_viewer":
            # Run log viewer dashboard
            logger.info("Starting log viewer dashboard...")
            from live_dashboard.log_viewer import run_streamlit_dashboard, run_simple_dashboard
            try:
                run_streamlit_dashboard()
            except Exception as e:
                logger.warning(f"Streamlit dashboard failed: {e}")
                logger.info("Falling back to simple terminal dashboard...")
                run_simple_dashboard()

        elif args.mode == "demo":
            # Run demo
            logger.info("Running demo...")
            subprocess.run([sys.executable, "demo.py"])

        else:
            print(f"Mode '{args.mode}' not implemented yet.")
            print("Available modes: full, pipeline, processing, simple_dashboard, streamlit_dashboard, log_viewer, demo")

    except KeyboardInterrupt:
        logger.info("StreamAlpha shutdown requested by user")
    except Exception as e:
        logger.error(f"StreamAlpha encountered an error: {e}")
        sys.exit(1)

    logger.info("StreamAlpha shutdown complete")

if __name__ == "__main__":
    main()
