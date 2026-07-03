from imports import pd, datetime
from classes import LineRoute, Vehicle, BusStop, WeatherHistory, APIQuery, WeatherRow
from config import LINES, LOCAL
from analyze_gps import analyze_vehicle_track_history
import multiprocessing

def create_vehicles(df, df_l, df_bs):
    veh_list = []
    for _, row in df.iterrows():
        df_list_A = df_l[(df_l["line"].isin([row['Lines']])) & (df_l['direction'].isin(['A']))]
        df_list_A = df_list_A.sort_values(by='level', ascending=True)
        df_tracks_A = []
        for _, rowA in df_list_A.iterrows():
            df_tracks_A.append(LineRoute(rowA, df_bs))

        df_list_B = df_l[(df_l["line"].isin([row['Lines']])) & (df_l['direction'].isin(['B']))]
        df_list_B = df_list_B.sort_values(by='level', ascending=True)
        df_tracks_B = []
        for _, rowB in df_list_B.iterrows():
            df_tracks_B.append(LineRoute(rowB, df_bs))

        df_tracks_A = [x for x in df_tracks_A if x.trackBS is not None]
        df_tracks_B = [x for x in df_tracks_B if x.trackBS is not None]
        
        if len(df_tracks_A) == 0 or len(df_tracks_B) == 0:
            continue

        v:Vehicle = Vehicle(row['Lines'], row['VehicleNumber'], row['Brigade'], df_tracks_A, df_tracks_B)
        veh_list.append(v)
    return veh_list

def create_busstops_dico(df_bs):
    dico = {}
    for bs in df_bs.iterrows():
        obj = BusStop(bs[1]['id'], bs[1]['x'], bs[1]['y'], bs[1]['name'], bs[1]['set_id'])
        dico[obj.id] = obj
    return dico

def create_stopsets_dico(stops_dico):
    dico = {}
    for id in stops_dico:
        bs = stops_dico[id]
        dico[bs.set_id] = (bs.x, bs.y)
    return dico

def create_used_set_df(bus_sets, stops):
    sets_dico = create_stopsets_dico(stops)
    used_sets_dico = { your_key: sets_dico[your_key] for your_key in bus_sets }
    return used_sets_dico

def prepare_lines_busstops_dict(df_l):
    df = df_l.drop_duplicates(subset=["line", "direction"], keep='first')
    df['count'] = df['track'].apply(lambda x: len(x.split(" ")))
    df = df[['line', 'direction', 'count']]
    return df

def create_initial_frames(veh_list, df_gps):
    ret = []
    for i in range(len(veh_list)):
        vehicle:Vehicle = veh_list[i]
        df = df_gps[(df_gps['Lines'] == vehicle.line) & (df_gps['VehicleNumber'] == vehicle.veh_num) & (
                df_gps['Brigade'] == vehicle.brigade)]
        df['Lines'] = df['Lines'].astype('string')
        df['Brigade'] = df['Brigade'].astype('string')
        df['VehicleNumber'] = df['VehicleNumber'].astype('string')
        df = df.sort_values(by='Time', ascending=True)
        df = df.drop_duplicates(subset='Time')
        ret.append(df)
        #print("done " + str(i) + " out of " + str(len(veh_list)))
    return ret

def get_courses_df(df_lines, course_ids):
    all_lines = []
    all_names = []
    all_directions = []
    all_first_stop = []
    all_last_stop = []
    all_types = []
    all_levels = []
    all_city_from = []
    all_city_to = []
    for _, row in df_lines.iterrows():
        course_id = course_ids[(course_ids['course_name'] == row.code) 
                            & (course_ids['line'] == row.line)]
        if(not course_id.empty):
            all_lines.append(row.line)
            all_names.append(row.code)
            all_directions.append(row.direction)
            all_first_stop.append(row.track.split(" ")[0])
            all_last_stop .append(row.track.split(" ")[-1])
            all_types.append(row.type)
            all_levels.append(row.level)
            all_city_from .append(row.city_code_from)
            all_city_to.append(row.city_code_to)
    
    ret = pd.DataFrame(
        data = {
            'line': all_lines,
            'name': all_names,
            'direction': all_directions,
            'first_stop': all_first_stop,
            'last_stop': all_last_stop,
            'type': all_types,
            'level': all_levels,
            'city_code_from': all_city_from,
            'city_code_to': all_city_to
        })

    return ret

def build_data_model(df_gps, df_l, df_bs, df_courses, day_date):
    if len(LINES) > 0:
        df_gps = df_gps[df_gps['Lines'].isin(LINES)]

    df_vehicles = df_gps[['Lines', 'VehicleNumber', 'Brigade']].drop_duplicates()
    df_vehicles['veh_id'] = df_vehicles['Lines'].astype(str) + '_' + df_vehicles['VehicleNumber'].astype(str) + "_" + df_vehicles['Brigade'].astype(str)
    df_vehicles = df_vehicles.drop_duplicates().sort_values(by=['veh_id'])
    stops = create_busstops_dico(df_bs)
    veh_list = create_vehicles(df_vehicles, df_l, stops)
    frames = create_initial_frames(veh_list, df_gps)
    
    all_veh_count = len(veh_list)

    items = [(veh_list[i], frames[i], i, all_veh_count, day_date, df_courses[(df_courses['line_number'].isin([str(veh_list[i].line)]))])
             for i in range(all_veh_count)]
    all_frames = []
    all_cases = []

    print("Start analyze")
    start_time = datetime.datetime.now()

    if LOCAL:
        with multiprocessing.Pool() as pool:
            for res in pool.map(analyze_vehicle_track_history, items):
                if res is not None:
                    all_frames.append(res[0])
                    all_cases.append(res[1])
    else:
        for i in range(all_veh_count):
            res = analyze_vehicle_track_history(items[i])
            if res is not None:
                all_frames.append(res[0])
                all_cases.append(res[1])

    if len(all_frames) > 0:
        ret0 = pd.concat(all_frames)
        ret1 = pd.concat(all_cases)
        ret1.reset_index(inplace=True, drop=True)
        
        bus_sets = ret0['bus_stop_id'].str[:-2].drop_duplicates().tolist()
        used_sets = create_used_set_df(bus_sets, stops)
        ret0 = add_weather_context(ret0, used_sets, day_date)

        track_ids = ret1[['course_name', 'line']].drop_duplicates()
        df_tracks = get_courses_df(df_l, track_ids)

        delta = datetime.datetime.now() - start_time
        print(f"Finished analyzing vehicles in {delta.seconds}s")

        return (ret0, ret1, df_tracks)
    else:
        print(f"No frames found")
        return None

def add_weather_context(res_df:pd.DataFrame, used_sets:dict, day:datetime.datetime):
    start_time = datetime.datetime.now()
    weather:WeatherHistory = get_weather_data(used_sets, day)
    print(f'Finished making API weather calls in {(datetime.datetime.now() - start_time).seconds/60:02f}min!')
    start_time = datetime.datetime.now()
    temperature = []
    humidity = []
    wind_speed = []
    rain = []
    snow = []
    weather_info = []
    for _, row in res_df.iterrows():
        time = row.time.to_pydatetime()
        stop = row.bus_stop_id[:-2]
        weather_data:WeatherRow = weather[stop].get_row(time)
        temperature.append(weather_data.temperature)
        humidity.append(weather_data.humidity)
        wind_speed.append(weather_data.wind_speed)
        rain.append(weather_data.rain)
        snow.append(weather_data.snow)
        weather_info.append(weather_data.weather_info)
    res_df['temperature'] = temperature
    res_df['humidity'] = humidity
    res_df['wind_speed'] = wind_speed
    res_df['rain'] = rain
    res_df['snow'] = snow
    res_df['weather_info'] = weather_info
    res_df['temperature'] = res_df['temperature'].astype('float')
    res_df['humidity'] = res_df['humidity'].astype('int')
    res_df['wind_speed'] = res_df['wind_speed'].astype('float')
    res_df['rain'] = res_df['rain'].astype('float')
    res_df['snow'] = res_df['snow'].astype('float')
    res_df['weather_info'] = res_df['weather_info'].astype('str')
    print(f'Finished adding weather context to Event Log in {(datetime.datetime.now() - start_time).seconds/60:02f}min!')
    return res_df

def get_weather_data(used_sets:dict, day:datetime.datetime):
    ret = {}
    all_ind = len(used_sets.keys())
    items = [(set_id, used_sets[set_id], day, ind, all_ind) for ind, set_id in enumerate(used_sets.keys())]

    with multiprocessing.Pool() as pool:
        for res in pool.map(create_weather_history, items):
            if res is not None:
                ret[res[0]] = res[1]
    return ret

def create_weather_history(tup:tuple):
    start_date = datetime.datetime.now()
    set_id = tup[0]
    set_loc = tup[1]
    day = tup[2]
    ind = tup[3]
    all_ind = tup[4]
    query = APIQuery(set_loc, set_id, day)
    weath = WeatherHistory(query)
    #print(f'Done set {set_id} ({ind:02d} out of {all_ind - 1:02d}) in {(datetime.datetime.now() - start_date).seconds}s')
    return (set_id, weath)

