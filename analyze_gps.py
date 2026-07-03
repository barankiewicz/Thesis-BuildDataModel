from imports import pd, np, datetime
from classes import State, Vehicle
from config import CONST_LAT_SCALE, LON_MRG, LAT_MRG
from helper_functions import get_percentage_of_travelled_section, check_intersection, calc_dist

def get_closest_3_stops(track, x, y):
    df = pd.DataFrame(track, columns=['stop'])
    df['dist'] = df.apply(
             lambda stop: np.sqrt(np.power(abs(stop.iloc[0].x - x), 2) +
                               np.power(CONST_LAT_SCALE * abs(stop.iloc[0].y - y), 2)), axis=1)
    ind = df['dist'].idxmin()

    next_busstops = []
    for i in range(ind, ind+3):
        if i < len(track):
            next_busstops.append(track[i])

    return next_busstops

def get_next_crossed_busstop(next_busstops, df_gps, curr_iter):
    for busstop in next_busstops:
        for i in range(curr_iter, curr_iter + 4):
            if i + 1 < len(df_gps.index):
                curr_row = df_gps.iloc[i]
                next_row = df_gps.iloc[i + 1]
                if check_intersection(curr_row['Lon'], curr_row['Lat'],
                                              next_row['Lon'], next_row['Lat'], busstop.x,
                                              busstop.y):
                    return busstop
    return None

def track_analyze_state_unknown(df_gps, line_A, line_B, curr_iter):
    row = df_gps.iloc[curr_iter]
    A_next_busstops = get_closest_3_stops(line_A, row['Lon'], row['Lat'])
    B_next_busstops = get_closest_3_stops(line_B, row['Lon'], row['Lat'])

    A_next_stop = A_next_busstops[-1]
    B_next_stop = B_next_busstops[-1]
    A_dist_to_next_stop = []
    B_dist_to_next_stop = []
    for i in range(curr_iter, curr_iter + 5):
        if i < len(df_gps.index):
            it_row = df_gps.iloc[i]
            A_dist = calc_dist(it_row['Lon'], it_row['Lat'], A_next_stop.x, A_next_stop.y)
            B_dist = calc_dist(it_row['Lon'], it_row['Lat'], B_next_stop.x, B_next_stop.y)
            A_dist_to_next_stop.append(A_dist)
            B_dist_to_next_stop.append(B_dist)

    if abs(A_dist_to_next_stop[0] - A_dist_to_next_stop[-1]) < LON_MRG and abs(B_dist_to_next_stop[0] - B_dist_to_next_stop[-1]) < LON_MRG:
        return State.UNKNOW, None

    if A_dist_to_next_stop[-1] - A_dist_to_next_stop[0] < B_dist_to_next_stop[-1] - B_dist_to_next_stop[0]:
        next_bus_stop = get_next_crossed_busstop(A_next_busstops, df_gps, curr_iter)
        if next_bus_stop is not None:
            return State.A, next_bus_stop
    else:
        next_bus_stop = get_next_crossed_busstop(B_next_busstops, df_gps, curr_iter)
        if next_bus_stop is not None:
            return State.B, next_bus_stop
    return State.UNKNOW, None

def analyze_state_waiting(df_gps, curr_iter, vehicle):
    curr_location = df_gps.iloc[curr_iter]
    for i in range(curr_iter, curr_iter + 5):
        if i < len(df_gps.index):
            future_location = df_gps.iloc[i]
    diff_lon = abs(curr_location["Lon"] - future_location["Lon"])
    diff_lat = abs(curr_location["Lat"] - future_location["Lat"])

    if diff_lon < LON_MRG and diff_lat < LAT_MRG:
        return State.WAITING

    if vehicle.lastDirection == State.A:
        return State.B
    elif vehicle.lastDirection == State.B:
        return State.A


def find_ride(veh, ride_id):
    for ride in veh.rides:
        if ride.ride_id == ride_id:
            return ride
    return None


def remove_unfinished_tracks(df:pd.DataFrame, veh:Vehicle, day:datetime):
    frames = []
    start_index = 0
    started = False
    current_stops_limit = None
    last_stop_time = None
    last_stop = 0

    for index, row in df.iterrows():
        if row.next_bus_stop == 0 and row.visiting_bus_stop == 1 and row.time.date() == day:
            start_index = index
            started = True
            
            last_stop_time = row.time
            last_stop = 0
            if row.direction == 'B':
                direction = 'B'
                for track in veh.routesB:
                    if track.code == row.course_name:
                        current_stops_limit = len(track.track)
                        break
            else:
                direction = 'A'
                for track in veh.routesA:
                    if track.code == row.course_name:
                        current_stops_limit = len(track.track)
                        break
            continue
        if started and (row.direction != direction or row.next_bus_stop != last_stop + 1):
            started = False
            continue
        if row.visiting_bus_stop == 1 and started:
            delta = row.time - last_stop_time
            if delta.seconds/60.0 >= 30:
                started = False
                last_stop_time = None
            else:
                last_stop += 1
                last_stop_time = row.time
        if not started:
            continue
        if row.next_bus_stop == current_stops_limit - 1 and row.visiting_bus_stop == 1:
            frames.append(df.iloc[start_index:index+1])
            started = False
            continue

    if len(frames) == 0:
        return None

    veh_id = df.iloc[0].line + '_' + df.iloc[0].vehicle_number + '_' + \
                             df.iloc[0].brigade

    cases = []
    for i in range(len(frames)):
        frame = frames[i]

        first_row = frame.iloc[0]
        ride_id = veh_id + '_' + first_row.time.strftime('%y%m%d%H%M') + "_" + first_row.direction
        frame['ride_id'] = ride_id
        frame['vehicle_id'] = veh_id

        ride = find_ride(veh, first_row.ride_id_timetable)
        cases.append(pd.DataFrame(
        data={
            'ride_id': ride_id,
            'vehicle_id': veh_id,
            'course_name': first_row.course_name,
            'line': first_row.line,
            'vehicle_number': first_row.vehicle_number,
            'brigade': first_row.brigade,
            'direction': first_row.direction,
            'ride_type': ride.ride_type if ride is not None else '',
            'ride_day_type': ride.day_type if ride is not None else '',
            'ride_is_on_time': ride.is_on_time if ride is not None else -1,
            'ride_id_timetable': ride.ride_id if ride is not None else ''
        }, 
        index=[0]))

    return (pd.concat(frames), pd.concat(cases))


def analyze_vehicle_track_history(tup):
    vehicle:Vehicle = tup[0]
    df_gps:pd.DataFrame = tup[1]
    ind:int = tup[2]
    all_veh:int = tup[3]
    day:datetime.datetime = tup[4]
    df_courses:pd.DataFrame = tup[5]
    start_time = datetime.datetime.now()
    vehicle.day = day

    index = 0
    try:
        if df_gps.iloc[0].Time.date() != day: #not the day that we're looking for!
            # print(f"done {ind:04d} out of {(all_veh - 1):04d} in {(datetime.datetime.now() - start_time).seconds:02d}s and \
            #     matched 00 out of 00 courses (wrong day)")
            return None
        last_intersection_time = None
        while (index < len(df_gps.index)):
            curr_row = df_gps.iloc[index]
            if vehicle.state == State.UNKNOW:
                route_A = vehicle.routesA[0].trackBS
                route_B = vehicle.routesB[0].trackBS
                state_and_next_busstop = track_analyze_state_unknown(df_gps, route_A, route_B, index)
                vehicle.update_state(state_and_next_busstop[0], state_and_next_busstop[1])
            elif vehicle.state == State.A or vehicle.state == State.B:
                if index == 0:
                    index += 1
                    continue
                prev_row = df_gps.iloc[index - 1]

                if last_intersection_time != None and (curr_row.Time - last_intersection_time).seconds/60 >= 20:
                    last_intersection_time = curr_row.Time
                    vehicle.update_state(State.UNKNOW)
                    continue

                if (curr_row.Time - prev_row.Time).seconds/60 >= 60:
                    vehicle.update_state(State.UNKNOW)
                    continue

                last_stop = vehicle.get_last_stop()
                next_stop = vehicle.get_next_stop()
                if check_intersection(prev_row.Lon, prev_row.Lat, curr_row.Lon, curr_row.Lat,next_stop.x, next_stop.y):
                    div = get_percentage_of_travelled_section(prev_row.Lon, prev_row.Lat, curr_row.Lon, curr_row.Lat, next_stop.x, next_stop.y)
                    tmp_time = div * (curr_row.Time - prev_row.Time).total_seconds()
                    intersection_time = prev_row.Time + datetime.timedelta(0, tmp_time)
                    last_intersection_time = intersection_time

                    if vehicle.next_stop_index == 1: #Achieved 2nd stop; search for ride
                        vehicle.search_for_ride(df_courses, intersection_time)

                    vehicle.history.add_row(intersection_time)
                    vehicle.achieve_next_stop()
                    if vehicle.next_stop_index == 1:
                        index += 1
                        continue

                section_part = get_percentage_of_travelled_section(last_stop.x, last_stop.y, next_stop.x, next_stop.y,curr_row.Lon, curr_row.Lat)
                if vehicle.search_for_first_stop and vehicle.next_stop_index == 1: #
                    if section_part >= 0.1:
                        vehicle.history.correct_row(prev_row.Time)
                        vehicle.search_for_first_stop = False
            index += 1

        res = vehicle.get_result()
        # print(f"done {ind:04d} out of {(all_veh - 1):04d} in {(datetime.datetime.now() - start_time).seconds:02d}s and \
        #     matched {res[3] if res is not None else 0:02d} out of {res[2] if res is not None else 0:02d} courses")
        return res
    except Exception as e:
        print(f'veh {vehicle}, exception: {e}')
        #raise e