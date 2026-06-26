import os
import datetime

import numpy as np
import xarray as xr

from gdal2numpy.module_Numpy2GTiff import Numpy2GTiffMultiBanda

from ..cli.module_log import Logger
from ..utils import filesystem, module_s3, module_rasters, module_hypermeteo
from ..utils.status_exception import StatusException
from ..utils.filesystem import tempdir


class _NowRadarRetriever():
    """
    Class to retrieve NowRadar rainfall forecast data from the Hypermeteo API.
    """

    name = 'NowRadarRainfallProcessor'

    dataset_name = 'NOWRADAR_ITA_1KM_5MIN'
    variable_name = 'rainrate'

    _data_provider_auth_service = 'https://api.hypermeteo.com/auth-b2b/authenticate'
    _data_provider_service = 'https://api.hypermeteo.com/b2b-binary/ogc/geoserver/wcs'

    # if NOWRADAR_PROCESSOR_MODE use tempdir else use current working directory
    _tmp_data_folder = tempdir(f'{name}_tmp') if os.getenv('NOWRADAR_PROCESSOR_MODE') == "lambda" else os.path.join(os.getcwd(), f'{name}_tmp')

    def __init__(self):
        if not os.path.exists(self._tmp_data_folder):
            os.makedirs(self._tmp_data_folder)


    # REGION: [ Authentication ] ---------------------------------------------

    def authenticate(self):
        return module_hypermeteo.authenticate(self._data_provider_auth_service)


    # REGION: [ Argument validation ] ----------------------------------------

    def argument_validation(self, **kwargs):
        """
        Validate the arguments passed to the retriever.
        """

        lat_range = kwargs.get('lat_range', None)
        long_range = kwargs.get('long_range', None)
        time_range = kwargs.get('time_range', None)
        time_start = time_range[0] if type(time_range) in [list, tuple] else time_range
        time_end = time_range[1] if type(time_range) in [list, tuple] else None
        time_delta = kwargs.get('time_delta', 5)
        strict_time_range = kwargs.get('strict_time_range', False)
        out_format = kwargs.get('out_format', None)
        bucket_destination = kwargs.get('bucket_destination', None)
        out = kwargs.get('out', None)

        if lat_range is None:
            raise StatusException(StatusException.INVALID, 'Cannot process without a lat_range')
        if type(lat_range) is not list or len(lat_range) != 2:
            raise StatusException(StatusException.INVALID, 'lat_range must be a list of 2 elements')
        if type(lat_range[0]) not in [int, float] or type(lat_range[1]) not in [int, float]:
            raise StatusException(StatusException.INVALID, 'lat_range elements must be float')
        if lat_range[0] < -90 or lat_range[0] > 90 or lat_range[1] < -90 or lat_range[1] > 90:
            raise StatusException(StatusException.INVALID, 'lat_range elements must be in the range [-90, 90]')
        if lat_range[0] > lat_range[1]:
            raise StatusException(StatusException.INVALID, 'lat_range[0] must be less than lat_range[1]')

        if long_range is None:
            raise StatusException(StatusException.INVALID, 'Cannot process without a long_range')
        if type(long_range) is not list or len(long_range) != 2:
            raise StatusException(StatusException.INVALID, 'long_range must be a list of 2 elements')
        if type(long_range[0]) not in [int, float] or type(long_range[1]) not in [int, float]:
            raise StatusException(StatusException.INVALID, 'long_range elements must be float')
        if long_range[0] < -180 or long_range[0] > 180 or long_range[1] < -180 or long_range[1] > 180:
            raise StatusException(StatusException.INVALID, 'long_range elements must be in the range [-180, 180]')
        if long_range[0] > long_range[1]:
            raise StatusException(StatusException.INVALID, 'long_range[0] must be less than long_range[1]')

        if time_delta is None:
            time_delta = 5
        if type(time_delta) is not int:
            raise StatusException(StatusException.INVALID, 'time_delta must be an integer')
        if time_delta % 5 != 0:
            raise StatusException(StatusException.INVALID, 'time_delta must be a multiple of 5')

        if time_start is None:
            raise StatusException(StatusException.INVALID, 'Cannot process without a time valued')
        if type(time_start) is not str:
            raise StatusException(StatusException.INVALID, 'time_start must be a string')
        try:
            time_start = datetime.datetime.fromisoformat(time_start)
        except ValueError:
            raise StatusException(StatusException.INVALID, 'time_start must be a valid datetime iso-format string')

        if time_end is not None:
            if type(time_end) is not str:
                raise StatusException(StatusException.INVALID, 'time_end must be a string')
            try:
                time_end = datetime.datetime.fromisoformat(time_end)
            except ValueError:
                raise StatusException(StatusException.INVALID, 'time_end must be a valid datetime iso-format string')
            if time_start > time_end:
                raise StatusException(StatusException.INVALID, 'time_start must be less than time_end')
            if time_end - time_start > datetime.timedelta(hours=3):
                raise StatusException(StatusException.INVALID, 'Time range must be less than or equal to 3 hours')

        # DOC: snap to 5-minute boundaries
        time_start = time_start.replace(minute=(time_start.minute // 5) * 5, second=0, microsecond=0)
        time_end = time_end.replace(minute=(time_end.minute // 5) * 5, second=0, microsecond=0) if time_end is not None else time_start + datetime.timedelta(hours=1)

        if strict_time_range is not None:
            if type(strict_time_range) is not bool:
                raise StatusException(StatusException.INVALID, 'strict_time_range must be a boolean')

        if out_format is not None:
            if type(out_format) is not str:
                raise StatusException(StatusException.INVALID, 'out_format must be a string or null')
            if out_format not in ['netcdf', 'json', 'dataframe']:
                raise StatusException(StatusException.INVALID, 'out_format must be one of ["netcdf", "json", "dataframe"]')

        if bucket_destination is not None:
            if type(bucket_destination) is not str:
                raise StatusException(StatusException.INVALID, 'bucket_destination must be a string')
            if not bucket_destination.startswith('s3://'):
                raise StatusException(StatusException.INVALID, 'bucket_destination must start with "s3://"')

        if out is not None:
            if type(out) is not str:
                raise StatusException(StatusException.INVALID, 'out must be a string')
            dirname, _ = os.path.split(out)
            if dirname != '' and not os.path.exists(dirname):
                os.makedirs(dirname)

        return {
            'lat_range': lat_range,
            'long_range': long_range,
            'time_start': time_start,
            'time_end': time_end,
            'time_delta': time_delta,
            'strict_time_range': strict_time_range,
            'out_format': out_format,
            'bucket_destination': bucket_destination,
            'out': out,
        }


    # REGION: [ Data retrieval ] ---------------------------------------------

    def retrieve_data(self, auth_token, lat_range, long_range, time_start, time_end=None, timedelta_minutes=5):

        delta_hours = timedelta_minutes // 60
        delta_minutes = (timedelta_minutes - (delta_hours * 60))

        time_start = time_start.replace(
            minute=(time_start.minute // delta_minutes) * delta_minutes if delta_hours == 0 else 0,
            second=0,
            microsecond=0
        )
        time_end = time_end.replace(
            hour=time_end.hour,
            minute=((time_end.minute // delta_minutes) * delta_minutes) if delta_hours == 0 else 0,
            second=0,
            microsecond=0
        )

        datetime_list = []
        if time_end is not None:
            current_time = time_start
            while current_time <= time_end:
                datetime_list.append(current_time)
                current_time += datetime.timedelta(hours=delta_hours, minutes=delta_minutes)
        else:
            datetime_list.append(time_start)

        filename_list = []
        for moment in datetime_list:
            response = module_hypermeteo.get_coverage(
                data_service=self._data_provider_service,
                auth_token=auth_token,
                coverage_id=f'{self.dataset_name}__{self.variable_name}',
                lat_range=lat_range,
                long_range=long_range,
                time_start=moment,
                time_end=None
            )

            netcdf_filename = module_rasters.get_netcdf_filename(self.dataset_name, self.variable_name, lat_range, long_range, moment)
            tmp_filename = os.path.join(self._tmp_data_folder, netcdf_filename)
            if response.ok:
                module_rasters.write_file_from_response(response, tmp_filename)
                filename_list.append(tmp_filename)
            else:
                Logger.error(f'[{response.status_code}] - Error during data retrieving (file "{tmp_filename}"). Server response: {response.content.decode("utf-8")}')

        return filename_list


    def build_dataset_for_files(self, data_filenames):
        dss = [xr.open_dataset(df) for df in data_filenames]
        ds = xr.concat(dss, dim='time')
        ds = ds.assign_coords(
            lat=np.round(ds.lat.values, 4),
            lon=np.round(ds.lon.values, 4),
        )
        ds = ds.sortby('time')
        values = ds[self.variable_name]
        ds = ds.drop_dims('runtime')
        ds[self.variable_name] = values[0]
        ds = ds.drop_vars('runtime')
        return ds


    def create_timestamp_raster(self, dataset):
        timestamps = [datetime.datetime.fromisoformat(str(ts).replace('.000000000', '')) for ts in dataset.time.values]

        merged_raster_filename = module_rasters.get_raster_filename(
            self.dataset_name, self.variable_name,
            None,
            None,
            (None, dataset.time.values[-1])
        )
        merged_raster_filepath = os.path.join(self._tmp_data_folder, merged_raster_filename)

        xmin, xmax = dataset.lon.min().item(), dataset.lon.max().item()
        ymin, ymax = dataset.lat.min().item(), dataset.lat.max().item()
        nx, ny = dataset.dims['lon'], dataset.dims['lat']
        pixel_size_x = (xmax - xmin) / nx
        pixel_size_y = (ymax - ymin) / ny

        data = dataset.sortby('lat', ascending=False)[self.variable_name].values
        geotransform = (xmin, pixel_size_x, 0, ymax, 0, -pixel_size_y)
        projection = dataset.attrs.get('crs', 'EPSG:4326')

        Numpy2GTiffMultiBanda(
            data,
            geotransform,
            projection,
            merged_raster_filepath,
            format="COG",
            save_nodata_as=-9999.0,
            metadata={
                'band_names': [ts.isoformat() for ts in timestamps],
                'type': 'rainfall',
                'um': 'mm'
            }
        )

        return merged_raster_filepath


    # REGION: [ Run ] --------------------------------------------------------

    def run(
        self,
        lat_range=None,
        long_range=None,
        time_range=None,
        time_delta=5,
        strict_time_range=False,
        out_format=None,
        bucket_destination=None,
        out=None,
        **kwargs
    ):
        """
        Run the NowRadar Rainfall Retriever.
        """

        try:

            # DOC: Authenticate against Hypermeteo
            auth_token = self.authenticate()
            if auth_token is None:
                raise StatusException(StatusException.DENIED, 'Error during hypermeteo authentication')

            # DOC: Validate the arguments
            validated_args = self.argument_validation(
                lat_range=lat_range,
                long_range=long_range,
                time_range=time_range,
                time_delta=time_delta,
                strict_time_range=strict_time_range,
                out_format=out_format,
                bucket_destination=bucket_destination,
                out=out,
            )
            lat_range = validated_args['lat_range']
            long_range = validated_args['long_range']
            time_start = validated_args['time_start']
            time_end = validated_args['time_end']
            time_delta = validated_args['time_delta']
            out_format = validated_args['out_format']
            bucket_destination = validated_args['bucket_destination']
            out = validated_args['out']
            Logger.debug(f"Running NowRadar Retriever with parameters: {validated_args}")

            # DOC: Retrieve data from Hypermeteo
            data_filenames = self.retrieve_data(
                auth_token=auth_token,
                lat_range=lat_range,
                long_range=long_range,
                time_start=time_start,
                time_end=time_end,
                timedelta_minutes=time_delta
            )
            if len(data_filenames) == 0:
                raise StatusException(StatusException.SKIPPED, 'No data available for the requested range')

            # DOC: Aggregate all datasets
            timeserie_dataset = self.build_dataset_for_files(data_filenames)

            # DOC: Compute cumulative sum
            timeserie_dataset = module_rasters.compute_cumsum(timeserie_dataset, self.variable_name)

            # DOC: Query based on spatio-temporal range
            query_dataset = module_rasters.dataset_query(timeserie_dataset, lat_range, long_range, [time_start, time_end])

            # DOC: Generate merged timestamp multiband raster
            merged_raster_filepath = self.create_timestamp_raster(query_dataset)

            # DOC: Upload to S3 if a bucket destination is provided
            merged_raster_s3_uri = None
            if bucket_destination is not None:
                merged_raster_s3_uri = f'{bucket_destination}/{os.path.basename(merged_raster_filepath)}'
                upload_status = module_s3.s3_upload(merged_raster_filepath, merged_raster_s3_uri)
                if not upload_status:
                    raise StatusException(StatusException.ERROR, f"Failed to upload data to bucket {merged_raster_s3_uri}")
                Logger.debug(f"Data stored in bucket: {merged_raster_s3_uri}")

            # DOC: Prepare output dataset
            out_data = dict()
            if out_format is not None:
                out_dataset = module_rasters.datasets_to_out_format(query_dataset, out_format, to_iso_format_columns=['time'])
                out_data = {'data': out_dataset}
                if out is not None:
                    if out_format == 'netcdf':
                        query_dataset.to_netcdf(out)
                    else:
                        import json as _json
                        with open(out, 'w') as f:
                            if out_format == 'json':
                                _json.dump(out_dataset, f)
                            else:
                                f.write(out_dataset)
                    Logger.debug(f"Output written to {out}")

            outputs = {
                'status': 'OK',
                **({'s3_uri': merged_raster_s3_uri} if merged_raster_s3_uri is not None else {}),
                **({'filepath': out} if out is not None else {}),
                **out_data
            }
            Logger.debug("Outputs prepared")

            # DOC: Clean up temporary data folder
            filesystem.garbage_folders(self._tmp_data_folder)
            Logger.debug(f'Cleaned up temporary data folder: {self._tmp_data_folder}')

            return outputs

        except Exception as ex:
            filesystem.garbage_folders(self._tmp_data_folder)
            Logger.debug(f'Cleaned up temporary data folder: {self._tmp_data_folder} before raising exception')
            raise ex
