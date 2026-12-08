
import math


def calculate_distance(home_lat, home_lon, school_lat, school_lon):
    """
    Calculate straight-line distance between home and school.
    Returns distance in kilometres.
    """

    earth_radius = 6371

    # Convert degrees into radians
    lat1 = math.radians(home_lat)
    lon1 = math.radians(home_lon)
    lat2 = math.radians(school_lat)
    lon2 = math.radians(school_lon)

    # Calculate differences
    lat_difference = lat2 - lat1
    lon_difference = lon2 - lon1

    # Haversine formula
    a = (
        math.sin(lat_difference / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin(lon_difference / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    distance = earth_radius * c

    return distance


def get_distance_band(distance):
    """
    Assign a distance band based on distance in kilometres.
    """

    if distance < 0:
        raise ValueError("Distance cannot be negative")

    if distance <= 1:
        return "BAND_1"

    elif distance <= 3:
        return "BAND_2"

    elif distance <= 6:
        return "BAND_3"

    else:
        return "NOT_ELIGIBLE"
