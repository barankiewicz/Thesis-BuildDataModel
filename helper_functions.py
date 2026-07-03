from config import CONST_LAT_SCALE, LOCAL, BUS_STOP_RADIUS
from imports import np, math
import logging

def log_or_print(str):
    if LOCAL:
        print(str)
    else:
        logging.info(str)

def get_row_str(cur):
    return f"time = {cur.Time}, LON = {cur.Lon}, LAT = {cur.Lat}"

def get_row_str_unfinished(cur):
    return f"time = {cur.time}, next_bus_stop = {cur.next_bus_stop} {cur.next_bus_stop_id}"

def print_table(tab):
    s = "["

    for item in tab:
        s += str(item) + " "

    s += "]"

    return s


def calc_dist(from_x, from_y, to_x, to_y):
    return math.sqrt(np.power(abs(from_x - to_x), 2) + np.power(abs(from_y * CONST_LAT_SCALE - to_y * CONST_LAT_SCALE), 2))


def get_percentage_of_travelled_section(x1, y1, x2, y2, xbs, ybs):
    if x2 == x1 and y2 == y1:
        return 0
    y1 *= CONST_LAT_SCALE
    y2 *= CONST_LAT_SCALE
    ybs *= CONST_LAT_SCALE

    if x2 == x1:
        tmp = y1
        y1 = x1
        x1 = tmp
        tmp = y2
        y2 = x2
        x2 = tmp
        tmp = xbs
        xbs = ybs
        ybs = tmp

    if x2 == x1:
        return 0

    a = (y2 - y1) / (x2 - x1)

    if a == 0:
        x = xbs
    else:
        b1 = y2 - x2 * a
        _a = -1 / a
        b2 = ybs - _a * xbs
        if a - _a == 0:
            x = xbs
        else:
            x = (b2 - b1) / (a - _a)

    sec_len = abs(x2 - x1)
    part_len = abs(x - x1)
    part2_len = abs(x2 - x)

    if part2_len / sec_len > 1:
        return 0
    if part_len / sec_len > 1:
        return 1
    return part_len / sec_len


def check_intersection(x1, y1, x2, y2, xbs, ybs):
    if x2 == x1 and y2 == y1:
        return False

    y1 *= CONST_LAT_SCALE
    y2 *= CONST_LAT_SCALE
    ybs *= CONST_LAT_SCALE

    if x2 == x1:
        tmp = y1
        y1 = x1
        x1 = tmp
        tmp = y2
        y2 = x2
        x2 = tmp
        tmp = xbs
        xbs = ybs
        ybs = tmp

    a = (y2 - y1) / (x2 - x1)
    b = y2 - x2 * a
    A = 1 + a * a
    B = 2 * a * (b - ybs) - 2 * xbs
    C = xbs * xbs + (b - ybs) * (b - ybs) - BUS_STOP_RADIUS * BUS_STOP_RADIUS

    delta = B * B - 4 * A * C

    if delta < 0:
        return False

    r1 = (-B - math.sqrt(delta)) / (2 * A)
    r2 = (-B + math.sqrt(delta)) / (2 * A)

    if r2 < r1:
        tmp = r2
        r2 = r1
        r1 = tmp

    if x2 < x1:
        tmp = x2
        x2 = x1
        x1 = tmp

    if r2 < x1 or x2 < r1:
        return False

    return True


