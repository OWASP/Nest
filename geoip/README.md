# GeoIP database

The Meilisearch proof of concept resolves a visitor IP address to coordinates so it
can sort chapters by distance, which Algolia does itself for `aroundLatLngViaIP`.

Meilisearch has no geo ranking rule, so the backend reads a MaxMind GeoLite2 City
database and turns the location into a `_geoPoint` sort at query time. The database
file is not kept in the repository: the licence allows redistributing it, but it wants
attribution and the same terms passed on to anyone who receives the data, and a current
copy with the old one destroyed within 30 days of a release, which a snapshot in git
history cannot keep to.

## Getting the file

1. Create a free account at <https://www.maxmind.com/en/geolite2/signup>.
2. Download the GeoLite2 City database in MaxMind DB format (`.tar.gz`).
3. Extract `GeoLite2-City.mmdb` from the archive into this directory, so the path is
   `geoip/GeoLite2-City.mmdb`.
4. Set the path in `backend/.env`. GeoIP is off in `.env.example` because the database
   is not in the repository, so turn it on there too:

   ```text
   DJANGO_SEARCH_GEOIP_ENABLED=True
   DJANGO_SEARCH_GEOIP_DB_PATH=/geoip/GeoLite2-City.mmdb
   ```

The local Compose file mounts this directory read-only at `/geoip` in the backend
container. When the file is missing, the lookup logs an error with a traceback and
searches simply run without a distance sort, so the stack still works. A failed path
is remembered for the life of the process, and an opened one is cached by path, so
restart the backend container after adding the file if it was already running, and
again after replacing it with a newer release: until it restarts, the process keeps
reading the copy it opened first. A restart only helps with the file itself. Changing
`DJANGO_SEARCH_GEOIP_DB_PATH` or the other GeoIP settings in `backend/.env` needs the
container recreated, because those are read when it starts.

## Searching through Meilisearch

The database only matters when chapters are searched through Meilisearch. The default
backend is Algolia, which resolves the visitor's address itself, so with
`DJANGO_SEARCH_BACKEND` left at `algolia` nothing here is used.

Set `DJANGO_SEARCH_BACKEND=meilisearch` in `backend/.env`, then recreate the backend
container: Compose reads that file when it creates the container, so a running one keeps
the value it started with and the commands below would still see `algolia`.

```text
docker compose -f docker-compose/local/compose.yaml --project-name=nest-local up --remove-orphans -d --force-recreate backend
```

Then build both indexes from inside the container: the search service host name and the
database are only reachable on the Compose network, so the command has to run where the
backend runs.

```text
docker compose -f docker-compose/local/compose.yaml --project-name=nest-local exec -w /home/owasp backend \
    python manage.py search_reindex chapters
docker compose -f docker-compose/local/compose.yaml --project-name=nest-local exec -w /home/owasp backend \
    python manage.py search_reindex projects
```

These commands assume the stack was started with the command above. If you started it another way, use the project name you started it with.

The indexes can also be built before the switch, by setting the backend for that one
command, which leaves the running server on `algolia` while they fill:

```text
docker compose -f docker-compose/local/compose.yaml --project-name=nest-local exec -w /home/owasp \
    -e DJANGO_SEARCH_BACKEND=meilisearch backend python manage.py search_reindex chapters
```

Build them before testing. A Meilisearch instance without the chapter index answers a
chapter search with empty results rather than falling back to anything.

## Seeing the distance sort locally

`DJANGO_PUBLIC_IP_ADDRESS` in `backend/.env` is the address the lookup uses, because
the development server never sees the visitor's address. It defaults to `127.0.0.1`,
which is not in the database, so every lookup returns nothing and the distance sort is
skipped. Set it to a real public IP to see the sort work.

## Licence

The database is MaxMind's GeoLite2 City data, and the GeoLite End User License
Agreement asks for three things:

- Attribution. The agreement's example wording is "This product includes GeoLite Data
  created by MaxMind, available from https://www.maxmind.com." A deployment needs it
  wherever the data is used, not only in this file.
- Passing the same terms on. The agreement puts the data under a share-alike licence, so
  anyone who receives it from a deployment gets it on the same terms.
- A reasonably current database. MaxMind releases updated versions regularly, and the
  agreement asks for the new version to be used promptly, with the old one destroyed
  within 30 days of the release.
