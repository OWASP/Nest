# GeoIP database

The Meilisearch proof of concept resolves a visitor IP address to coordinates so it
can sort chapters by distance, which Algolia does itself for `aroundLatLngViaIP`.

Meilisearch has no geo ranking rule, so the backend reads a MaxMind GeoLite2 City
database and turns the location into a `_geoPoint` sort at query time. The database
file is not in the repository because MaxMind's licence does not allow redistributing
it.

## Getting the file

1. Create a free account at <https://www.maxmind.com/en/geolite2/signup>.
2. Download the GeoLite2 City database in MaxMind DB format (`.tar.gz`).
3. Extract `GeoLite2-City.mmdb` from the archive into this directory, so the path is
   `geoip/GeoLite2-City.mmdb`.
4. Set the path in `backend/.env` (the value in `.env.example` already matches):

   ```
   DJANGO_SEARCH_GEOIP_ENABLED=True
   DJANGO_SEARCH_GEOIP_DB_PATH=/geoip/GeoLite2-City.mmdb
   ```

The local Compose file mounts this directory read-only at `/geoip` in the backend
container. When the file is missing, the lookup logs an error with a traceback and
searches simply run without a distance sort, so the stack still works. A failed path
is remembered for the life of the process, so restart the backend container after
adding the file if it was already running.
