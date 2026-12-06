from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any, NamedTuple

from cachetools import LRUCache
from mopidy import models
from pydora.utils import iterate_forever

from mopidy_pandora.uri import AdItemUri, PandoraUri

if TYPE_CHECKING:
    from mopidy_pandora.client import MopidyAPIClient

logger = logging.getLogger(__name__)


class StationCacheItem(NamedTuple):
    station: Any
    iter: Any


class TrackCacheItem(NamedTuple):
    ref: models.Ref
    track: models.Track


class PandoraSession:
    """The Pandora state that the backend and its providers share."""

    def __init__(self, api: MopidyAPIClient, sort_order: str) -> None:
        self.api = api
        self.sort_order = sort_order.lower()
        self.station_cache = StationCache(self, maxsize=5)
        self.track_cache = LRUCache(maxsize=10)

        # TODO: It shouldn't be necessary to keep track of the number of tracks
        # that have been skipped in the player anymore once
        # https://github.com/mopidy/mopidy/issues/1221 has been fixed.
        self.consecutive_track_skips = 0

    def reset_skip_limits(self):
        self.consecutive_track_skips = 0

    def lookup_track(self, uri):
        return self.track_cache[uri].track

    def get_next_track(self, station_id):
        try:
            station_iter = self.station_cache[station_id].iter
            track = next(station_iter)
        except Exception:
            logger.exception("Error retrieving next Pandora track.")
            return None

        track_uri = PandoraUri.factory(track)
        if isinstance(track_uri, AdItemUri):
            track_name = "Advertisement"
        else:
            track_name = track.song_name

        ref = models.Ref.track(name=track_name, uri=track_uri.uri)
        self.track_cache[track_uri.uri] = TrackCacheItem(ref, track)
        return ref

    def create_station_for_token(self, token):
        new_station = self.api.create_station(search_token=token)

        self.refresh_station_list()
        return PandoraUri.factory(new_station)

    def refresh_station_list(self):
        self.api.get_station_list(force_refresh=True)

    def get_station_list(self):
        stations = self.api.get_station_list()
        if stations:
            if self.sort_order == "a-z":
                stations.sort(key=lambda x: x.name, reverse=False)

            self._formatted_station_list(stations)
        return stations

    def _formatted_station_list(self, station_list):
        # Find QuickMix stations and move QuickMix to top
        quickmix_stations = []
        for i, station in enumerate(station_list.copy()):
            if station.is_quickmix:
                quickmix_stations = station.quickmix_stations
                if not station.name.endswith(" (marked with *)"):
                    station.name += " (marked with *)"
                station_list.insert(0, station_list.pop(i))
                break

        # Mark QuickMix stations
        for station in station_list:
            if station.id in quickmix_stations and not station.name.endswith("*"):
                station.name += "*"

        return station_list


class StationCache(LRUCache):
    def __init__(self, session, maxsize, getsizeof=None):
        super().__init__(maxsize, getsizeof=getsizeof)
        self.session = session

    def __missing__(self, key):
        station_id = key
        if re.match("^([SRCG])", station_id):
            pandora_uri = self.session.create_station_for_token(station_id)
            station_id = pandora_uri.station_id

        station = self.session.api.get_station(station_id)
        station_iter = iterate_forever(station.get_playlist)

        item = StationCacheItem(station, station_iter)
        self[station_id] = item

        return item
