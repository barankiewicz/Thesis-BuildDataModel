import datetime
import os, uuid
from azure.storage.blob import BlobServiceClient, BlobClient, ContainerClient, BlobBlock
import azure.functions as func
from preprocess import build_data_model
import pandas as pd
import tempfile
import time
import pyarrow
import io
from helper_tables import get_helper_blob
from config import LOCAL
from helper_functions import log_or_print
from imports import pd, datetime
from config import LOCAL
import time


def main(mytimer: func.TimerRequest) -> None:
    delta = 1
    day_date = (datetime.datetime.now() + datetime.timedelta(days=-delta)).date()
    day = (datetime.datetime.now() + datetime.timedelta(days=-delta)).strftime('%y%m%d')
    day_raw = (datetime.datetime.now() + datetime.timedelta(days=-delta)).strftime('%Y%m%d')
    day_next_raw = (datetime.datetime.now() + datetime.timedelta(days=-delta + 1)).strftime('%Y%m%d')

    print("Starting " + day + " at " + str(datetime.datetime.now()))
    start_time = datetime.datetime.now()

    raw_filenames = [day_raw + ".csv", day_next_raw + ".csv"]
    busstops_filename = day + "/" + day + "_ztm_busstops.csv"
    lines_filename = day + "/" + day + "_ztm_lines.csv"
    courses_filename = day + "/" + day + "_ztm_courses.parquet"
    days_filename = day + "/" + day + "_ztm_days.csv"
    cities_filename = day + "/" + day + "_ztm_cities.csv"

    # Get a Blob Service Client
    connect_str = os.getenv('AZURE_STORAGE_CONNECTION_STRING')
    blob_service_client = BlobServiceClient.from_connection_string(connect_str)
    
    print("Blob service client created:")
    
    # Download the blob to a local file
    raw_container = blob_service_client.get_container_client(container='raw-data')
    timetables_processed_container = blob_service_client.get_container_client(container='timetables-processed')
    print("timetables container opened")

    fp_raw = tempfile.NamedTemporaryFile()

    if LOCAL:
        with open(raw_filenames[0], 'r', encoding='utf-8') as f:
            f.seek(0)
            fp_raw.write(f.read().encode('utf-8'))
        with open(raw_filenames[1], 'r', encoding='utf-8') as f:
            f.seek(0)
            fp_raw.write(f.read().split('\n', 1)[1].encode('utf-8'))
    else:
        first_blob = raw_container.get_blob_client(raw_filenames[0])
        data = try_to_download(first_blob, raw_filenames[0]).decode('utf-8').replace('\r', '').encode('utf-8')
        fp_raw.write(data)

        lease = None
        try:
            second_blob = raw_container.get_blob_client(raw_filenames[1])
            lease = wait_until_lease(second_blob)
            log_or_print("LEASE ACQUIRED")
            data = try_to_download(second_blob, raw_filenames[1]).decode('utf-8').replace('\r', '').split('\n', 1)[1].encode('utf-8')
            fp_raw.write(data)
            lease.release()
        except:
            if lease is not None:
                lease.release()
        log_or_print("LEASE RELEASED")
    fp_raw.seek(0)
    fp_raw.read()

    print("Raw blobs downloaded:")

    fp_lines = tempfile.NamedTemporaryFile()
    fp_stops = tempfile.NamedTemporaryFile()
    fp_courses = tempfile.NamedTemporaryFile()
    fp_days = tempfile.NamedTemporaryFile()
    fp_cities = tempfile.NamedTemporaryFile()

    if LOCAL:
        with open(lines_filename, 'r', encoding='utf-8') as f:
            fp_lines.write(f.read().encode('utf-8'))
        with open(busstops_filename, 'r', encoding='utf-8') as f:
            fp_stops.write(f.read().encode('utf-8'))
        with open(days_filename, 'r', encoding='utf-8') as f:
            fp_days.write(f.read().encode('utf-8'))
        with open(cities_filename, 'r', encoding='utf-8') as f:
            fp_cities.write(f.read().encode('utf-8'))
        with open(courses_filename, 'rb') as f:
            #buf = io.BytesIO(f.read())
            fp_courses.write(f.read())
    else:
        fp_lines.write(try_to_download(timetables_processed_container, lines_filename))
        fp_stops.write(try_to_download(timetables_processed_container, busstops_filename))
        fp_courses.write(try_to_download(timetables_processed_container, courses_filename))
        fp_days.write(try_to_download(timetables_processed_container, days_filename))
        fp_cities.write(try_to_download(timetables_processed_container, cities_filename))

    print("Helper blobs downloaded:")

    fp_raw.seek(0)
    fp_lines.seek(0)
    fp_stops.seek(0)
    fp_courses.seek(0)
    fp_days.seek(0)
    fp_cities.seek(0)

    ###PREPROCESS
    df_gps = pd.read_csv(fp_raw,
                        header=0,
                        dtype={'Lines': str, 'Brigade': str, 'VehicleNumber': str, 'Lon': float,
                                        'Lat': float, 'Time': str, 'VehicleType': int},
                        parse_dates=['Time']
                        )

    df_gps['Lines'] = df_gps['Lines'].astype('category')
    df_gps['Brigade'] = df_gps['Brigade'].astype('category')
    df_gps['VehicleNumber'] = df_gps['VehicleNumber'].astype('category')

    df_gps = df_gps[~df_gps['Lines'].str.contains("N")]

    df_lines = pd.read_csv(fp_lines, dtype={'line': str, 'track': str, 'direction': str, 
                            'type': str, 'code': str, 'level': int}, header=0)
    df_lines = df_lines[~df_lines['line'].str.contains("N")]

    df_stops = pd.read_csv(fp_stops, dtype={'id': int, 'x': str, 'y': str, 'street': str, 'direction': str, 
                                'set_id': str, 'name': str, 'city_code': str, 'city_name': str}, header=0)
    #df_stops = df_stops[pd.to_numeric(df_stops['x'], errors='coerce').notnull()]

    df_stops['x'] = pd.to_numeric(df_stops['x'])
    df_stops['y'] = pd.to_numeric(df_stops['y'])

    df_courses = pd.read_parquet(fp_courses)
    df_courses['course_name'] = df_courses['course_name'].astype('category')
    df_courses['bus_stop_id'] = df_courses['bus_stop_id'].astype('category')
    df_courses['time_actual'] = pd.to_datetime(df_courses['time'], format='%H.%M') - pd.to_datetime(df_courses['time'], format='%H.%M').dt.normalize()

    df_days = pd.read_csv(fp_days, dtype={'day_code': str, 'day_name': str}, header=0)
    df_cities = pd.read_csv(fp_cities, dtype={'city_code': str, 'city_name': str}, header=0)


    fp_lines.close()
    fp_stops.close()
    fp_raw.close()
    fp_courses.close()
    fp_days.close()
    fp_cities.close()

    print("Data ready to be processed:")

    ret = build_data_model(df_gps, df_lines, df_stops, df_courses, day_date)
    
    if ret is None:
        print(f"Didn't found any frames for {day}")
        return
    df_stops['bus_stop_id'] = df_stops['id']
    df_stops = df_stops.drop(['id', 'x', 'y'], axis=1)
    df_stops = df_stops[['bus_stop_id','name','city_code','set_id','direction','city_name','street']]

    res_df = ret[0]
    cases_df = ret[1]
    tracks_df = ret[2]
    print("ANALYZING FINISHED")
    print(f"Matched {ret[1][ret[1]['ride_id_timetable'].str.len() > 0]['ride_id_timetable'].nunique() if ret is not None else 0} out of {ret[1]['ride_id'].nunique() if ret is not None else 0} courses")
    print("UPLOADING RESULTS")
    upload_helper_table(cases_df, blob_service_client, 'helper_cases', day_raw=day_raw)
    upload_helper_table(tracks_df, blob_service_client, 'helper_tracks', day_raw=day_raw)
    upload_helper_table(df_stops, blob_service_client, 'helper_stops', day_raw=day_raw)
    upload_helper_table(df_cities, blob_service_client, 'helper_cities', day_raw=day_raw)
    upload_helper_table(df_days, blob_service_client, 'helper_days', day_raw=day_raw)
    
    upload_event_log(res_df, blob_service_client, day_raw)

    ###UPLOAD

    print(f"Ended {day} at {datetime.datetime.now()} in {(datetime.datetime.now() - start_time).seconds/60.:.2f}min")


def upload_helper_table(df, blob_service_client, source_name, day_raw=None):
    if day_raw is None:
        source_filename = f'{source_name}.csv'
    else:
        source_filename = f'{day_raw}_{source_name}.csv'

    if LOCAL: #LOCAL
        df.to_csv(source_filename, index=False)
    else:
        ###HELPER TABLES
        fp_file = tempfile.NamedTemporaryFile()
        df.to_csv(fp_file, index=False)
        fp_file.seek(0)
        blob = get_helper_blob(source_filename, blob_service_client, day_raw)
        blob.upload_blob(fp_file, overwrite=True)
        fp_file.close()
    return

def upload_event_log(res_df, blob_service_client, day_raw):
    if LOCAL:
        res_df.to_csv(f'{day_raw}_processed.csv', index=False)
    else:
        processed_blob = blob_service_client.get_blob_client(container='event-log-data', blob=day_raw + "_processed.parquet")
        fp_processed = tempfile.NamedTemporaryFile()
        res_df.to_parquet(fp_processed, index=False, engine='pyarrow', allow_truncated_timestamps=True, use_deprecated_int96_timestamps=True)
        fp_processed.seek(0)
        block_list=[]
        chunk_size=131072
        while True:
            read_data = fp_processed.read(chunk_size)
            if not read_data:
                break # done
            blk_id = str(uuid.uuid4())
            processed_blob.stage_block(block_id=blk_id,data=read_data) 
            block_list.append(BlobBlock(block_id=blk_id))
        processed_blob.commit_block_list(block_list)
        fp_processed.close()

def try_to_download(blob, filename):
    i = 0
    while i < 6:
        try:
            if type(blob) is ContainerClient:
                return blob.download_blob(filename).readall()
            elif type(blob) is BlobClient:
                return blob.download_blob().readall()
        except Exception as e:
            print(f"Try {i}, error while downloading {filename}: {e}")
            i = i + 1
    raise f"Couldn't download {filename} after {i} tries"


def wait_until_lease(blob):
    while True:
        try:
            lease = blob.acquire_lease(lease_duration = -1)
            if lease is None:
                continue
            return lease
        except Exception as e:
            if e.error_code == 'LeaseAlreadyPresent':
                time.sleep(0.5)
                continue
            print(str(e))
            raise e