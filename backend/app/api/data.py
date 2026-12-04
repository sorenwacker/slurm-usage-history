import logging
import traceback
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException

from slurm_usage_history.history_files import HistoryFileError, merge_into_year_file

from ..core.admin_auth import get_current_superadmin
from ..core.auth import LEGACY_KEY_CLUSTER, verify_api_key
from ..core.config import get_settings
from ..core.safe_paths import path_within, single_path_component
from ..datastore_singleton import get_datastore
from ..db.clusters import get_cluster_db
from ..models.data_models import DataIngestionRequest, DataIngestionResponse

router = APIRouter()
settings = get_settings()
logger = logging.getLogger(__name__)


@router.post("/ingest", response_model=DataIngestionResponse)
async def ingest_data(
    request: DataIngestionRequest,
    key_cluster: str = Depends(verify_api_key),
) -> DataIngestionResponse:
    """Ingest job data for the cluster that owns the API key.

    Jobs are stored as parquet files under the key's cluster directory. A body
    hostname that names another cluster is rejected; a legacy key from
    ``API_KEYS`` is not bound to a cluster and may name any plain cluster.

    Args:
        request: Data ingestion request containing hostname and job records
        key_cluster: Cluster name the verified API key belongs to

    Returns:
        DataIngestionResponse with ingestion status
    """
    hostname = single_path_component(request.hostname, "hostname")
    if key_cluster == LEGACY_KEY_CLUSTER:
        cluster_name = hostname
    elif hostname.lower() == key_cluster.lower():
        cluster_name = key_cluster
    else:
        raise HTTPException(
            status_code=403, detail=f"API key belongs to cluster '{key_cluster}', not '{request.hostname}'"
        )
    data_dir = path_within(Path(settings.data_path), cluster_name, "data")

    try:
        data_dir.mkdir(parents=True, exist_ok=True)

        # Convert jobs to DataFrame
        jobs_data = [job.model_dump() for job in request.jobs]
        df = pd.DataFrame(jobs_data)

        # Convert datetime columns
        datetime_cols = ["Submit", "Start", "End"]
        for col in datetime_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col])

        # Normalize column names for consistency
        rename_map = {"AllocNodes": "Nodes", "AllocCPUS": "CPUs", "AllocGPUS": "GPUs"}
        df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

        # Add derived columns for efficient querying
        if "Submit" in df.columns:
            df["SubmitDay"] = df["Submit"].dt.normalize()
            df["SubmitYearMonth"] = df["Submit"].dt.to_period("M").astype(str)
            df["SubmitYearWeek"] = df["Submit"].dt.to_period("W").dt.start_time.dt.strftime("%Y-%m-%d")
            df["SubmitYear"] = df["Submit"].dt.year

        if "Start" in df.columns:
            df["StartDay"] = df["Start"].dt.normalize()
            df["StartYearMonth"] = df["Start"].dt.to_period("M").astype(str)
            # Vectorized so NaT (jobs that never started) stays NaT instead of raising
            df["StartYearWeek"] = df["Start"].dt.to_period("W").dt.start_time.dt.strftime("%Y-%m-%d")
            df["StartYear"] = df["Start"].dt.year

        # Calculate timing columns
        if "Submit" in df.columns and "Start" in df.columns:
            df["WaitingTimeHours"] = (df["Start"] - df["Submit"]).dt.total_seconds() / 3600.0
        if "Start" in df.columns and "End" in df.columns:
            df["ElapsedHours"] = (df["End"] - df["Start"]).dt.total_seconds() / 3600.0

        # One file per year; jobs already stored are replaced by the newer record
        years = df["SubmitYear"].unique() if "SubmitYear" in df.columns else []
        for year in sorted(years):
            year_file = data_dir / f"jobs_{year}.parquet"
            try:
                merged = merge_into_year_file(year_file, df[df["SubmitYear"] == year].copy())
            except HistoryFileError as e:
                # The stored history stays as it is; the agent sends the same window again on its next run
                logger.error(str(e))
                raise HTTPException(status_code=500, detail=f"Stored history for {year} cannot be read") from e
            logger.info(f"{year_file.name} holds {len(merged)} jobs after merging {len(df[df['SubmitYear'] == year])}")

        # Update submission stats
        db = get_cluster_db()
        db.update_submission_stats(cluster_name, len(request.jobs))

        # Trigger datastore reload for this hostname
        try:
            logger.info(f"Triggering datastore reload after ingesting data for {cluster_name}")
            datastore = get_datastore()
            datastore.load_data()
            logger.info(f"Datastore reload completed. New date range: {datastore.get_min_max_dates(cluster_name)}")
        except Exception as e:
            # Log but don't fail the ingestion
            logger.error(f"Failed to reload datastore after ingestion: {e}")
            logger.error(f"Traceback: {traceback.format_exc()}")

        return DataIngestionResponse(
            success=True,
            message=f"Successfully ingested {len(request.jobs)} jobs for {cluster_name}",
            jobs_processed=len(request.jobs),
            hostname=cluster_name,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error ingesting data for {cluster_name}: {e}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=500,
            detail=f"Error ingesting data: {e!s}",
        ) from e


@router.post("/reload")
async def reload_datastore(
    admin: str = Depends(get_current_superadmin),
) -> dict:
    """Manually trigger datastore reload.

    This endpoint forces a reload of all metadata from parquet files.
    Useful after data ingestion if automatic reload fails.
    Requires admin authentication.

    Returns:
        Status message with hostnames and date ranges
    """
    try:
        logger.info(f"Admin {admin} triggered manual datastore reload")
        datastore = get_datastore()
        datastore.load_data()

        # Get updated metadata
        hostnames = datastore.get_hostnames()
        date_ranges = {}
        for hostname in hostnames:
            min_date, max_date = datastore.get_min_max_dates(hostname)
            date_ranges[hostname] = {"min_date": min_date, "max_date": max_date}

        logger.info(f"Datastore reload completed. Hostnames: {hostnames}")

        return {
            "success": True,
            "message": f"Datastore reloaded successfully for {len(hostnames)} cluster(s)",
            "hostnames": hostnames,
            "date_ranges": date_ranges,
        }

    except Exception as e:
        logger.error(f"Manual datastore reload failed: {e}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=500,
            detail=f"Error reloading datastore: {e!s}",
        ) from e
