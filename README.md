# process-nowradar-retriever

PyGeoAPI process to retrieve nowcasting radar rainfall data from the **Hypermeteo** API.

## Overview

This package provides a retriever for the Hypermeteo `NOWRADAR_ITA_1KM_5MIN` nowcasting radar rainfall (`rainrate`) coverage. It can run in two modes:

- **local**: the retriever logic runs in-process (default, backward compatible)
- **lambda**: the PyGeoAPI processor invokes an AWS Lambda function that performs the retrieval

The retriever authenticates against the Hypermeteo B2B API, fetches NetCDF frames (stepping by a configurable `time_delta` in minutes) for a given spatial and temporal range, builds a cumulative rainfall multiband raster, and optionally uploads the result to an S3 bucket.

## Installation

```bash
pip install .
```

To include the PyGeoAPI processor:

```bash
pip install ".[pygeoapi]"
```

## Usage

### CLI

```bash
nowradar-retriever \
  --lat_range 43.8 44.2 \
  --long_range 12.4 12.9 \
  --time_range 2025-03-18T10:00:00 2025-03-18T11:00:00 \
  --time_delta 5 \
  --out_format json
```

### Python

```python
from process_nowradar_retriever import run_nowradar_retriever

result = run_nowradar_retriever(
    lat_range=[43.8, 44.2],
    long_range=[12.4, 12.9],
    time_range=["2025-03-18T10:00:00", "2025-03-18T11:00:00"],
    time_delta=5,
    out_format="json",
)
```

## Configuration

Copy `.env.example` to `.env` and set the values:

| Variable | Description |
| --- | --- |
| `NOWRADAR_PROCESSOR_MODE` | `local` or `lambda` |
| `NOWRADAR_RETRIEVER_LAMBDA_FUNCTION_NAME` | Lambda function name (required when mode is `lambda`) |
| `AWS_REGION` | AWS region (default `us-east-1`) |
| `HYPERMETEO_USERNAME` | Hypermeteo B2B API username |
| `HYPERMETEO_PASSWORD` | Hypermeteo B2B API password |
| `INT_API_TOKEN` | Token required by the PyGeoAPI process |

## Parameters

| Parameter | Description |
| --- | --- |
| `lat_range` | Latitude range `[lat_min, lat_max]` in EPSG:4326 |
| `long_range` | Longitude range `[long_min, long_max]` in EPSG:4326 |
| `time_range` | Time range `[time_start, time_end]` in ISO-8601 (UTC). Range must be ≤ 3 hours |
| `time_delta` | Time step in minutes between frames (multiple of 5, default 5) |
| `strict_time_range` | Check data availability until requested end time |
| `out` | Output file path |
| `out_format` | Output format: `netcdf`, `json`, or `dataframe` |
| `bucket_destination` | Optional S3 destination for the output |

## Deployment

A GitHub Actions workflow (`.github/workflows/docker-build.yml`) builds the Docker image and pushes it to the AWS ECR registry, then creates or updates the `nowradar-retriever` Lambda function.

## License

MIT
