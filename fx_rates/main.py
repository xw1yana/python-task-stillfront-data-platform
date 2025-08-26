import logging
import sys
import time
from datetime import datetime, date
from pathlib import Path
from .api_client import RiksbankApiClient
from .database import DatabaseManager


def setup_logging(log_level: str = "INFO") -> None:
    level = getattr(logging, log_level.upper(), logging.INFO)

    log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    Path("logs").mkdir(exist_ok=True)

    logging.basicConfig(
        level=level,
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(f"logs/fx_rates_{date.today().isoformat()}.log")
        ]
    )


class FxRatesDownloader:
    def __init__(self, db_path: str = "fx_rates.db"):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.api_client = RiksbankApiClient()
        self.database = DatabaseManager(db_path)

        self.database.initialize_database()
        self.logger.info("FX Rates Downloader initialized")

    def sync_series(self) -> int:
        self.logger.info("Starting series synchronization")

        try:
            series_list = self.api_client.get_fx_series()

            if not series_list:
                self.logger.warning("No FX series found from API")
                return 0

            self.logger.info(f"Retrieved {len(series_list)} FX series from API")

            saved_count = self.database.save_series(series_list)
            self.logger.info(f"Saved {saved_count} series to database")

            return saved_count

        except Exception as e:
            self.logger.error(f"Error syncing series: {e}")
            return 0

    def sync_observations(self) -> int:
        self.logger.info("Starting observations synchronization")

        try:
            series_list = self.database.get_series_list()

            if not series_list:
                self.logger.warning("No series found in database")
                return 0

            self.logger.info(f"Processing {len(series_list)} series")

            total_saved = 0
            successful_series = 0

            for i, series_id in enumerate(series_list):
                self.logger.debug(f"Processing series {series_id} ({i + 1}/{len(series_list)})")

                try:
                    if i > 0:
                        time.sleep(3)

                    observations = self.api_client.get_latest_observations(series_id)

                    if observations:
                        saved_count = self.database.save_observations(observations)
                        total_saved += saved_count
                        successful_series += 1

                        if saved_count > 0:
                            self.logger.info(f"Saved {saved_count} new observations for {series_id}")
                        else:
                            self.logger.debug(f"No new observations for {series_id}")
                    else:
                        self.logger.warning(f"No observations retrieved for {series_id}")

                except Exception as e:
                    self.logger.error(f"Error processing series {series_id}: {e}")
                    continue

            self.logger.info(
                f"Synchronization complete: {total_saved} observations saved from {successful_series}/{len(series_list)} series")

            self.database.update_metadata("last_sync", datetime.now().isoformat())

            return total_saved

        except Exception as e:
            self.logger.error(f"Error syncing observations: {e}")
            return 0

    def run_full_sync(self) -> tuple[int, int]:
        self.logger.info("Starting full synchronization")

        series_count = self.sync_series()

        observations_count = self.sync_observations()

        self.log_summary()

        return series_count, observations_count

    def log_summary(self) -> None:
        try:
            series_count = self.database.get_series_count()
            obs_count = self.database.get_observations_count()
            last_sync = self.database.get_metadata("last_sync")

            self.logger.info("=== Database Summary ===")
            self.logger.info(f"Total series: {series_count}")
            self.logger.info(f"Total observations: {obs_count}")
            self.logger.info(f"Last sync: {last_sync}")

        except Exception as e:
            self.logger.error(f"Error generating summary: {e}")

    def get_status(self) -> dict:
        try:
            return {
                "series_count": self.database.get_series_count(),
                "observations_count": self.database.get_observations_count(),
                "last_sync": self.database.get_metadata("last_sync"),
                "status": "healthy"
            }
        except Exception as e:
            return {
                "status": "error",
                "error": str(e)
            }


def main():
    import argparse

    parser = argparse.ArgumentParser(description="FX Rates Downloader")
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Set logging level"
    )
    parser.add_argument(
        "--db-path",
        default="fx_rates.db",
        help="Path to SQLite database file"
    )
    parser.add_argument(
        "--series-only",
        action="store_true",
        help="Only sync series, not observations"
    )
    parser.add_argument(
        "--observations-only",
        action="store_true",
        help="Only sync observations, not series"
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show current status and exit"
    )

    args = parser.parse_args()

    setup_logging(args.log_level)
    logger = logging.getLogger(__name__)

    logger.info("Starting FX Rates Downloader")

    try:
        downloader = FxRatesDownloader(args.db_path)

        if args.status:
            status = downloader.get_status()
            print(f"Status: {status['status']}")
            if status['status'] == 'healthy':
                print(f"Series: {status['series_count']}")
                print(f"Observations: {status['observations_count']}")
                print(f"Last sync: {status['last_sync']}")
            else:
                print(f"Error: {status['error']}")
            return 0

        if args.series_only:
            series_count = downloader.sync_series()
            logger.info(f"Series sync complete: {series_count} series")
        elif args.observations_only:
            obs_count = downloader.sync_observations()
            logger.info(f"Observations sync complete: {obs_count} observations")
        else:
            series_count, obs_count = downloader.run_full_sync()
            logger.info(f"Full sync complete: {series_count} series, {obs_count} observations")

        logger.info("Application completed successfully")
        return 0

    except KeyboardInterrupt:
        logger.info("Application interrupted by user")
        return 1
    except Exception as e:
        logger.error(f"Application failed: {e}")
        return 1


if __name__ == "__main__":
    exit(main())