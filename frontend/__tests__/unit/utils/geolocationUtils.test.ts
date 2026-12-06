import {
  calculateDistance,
  getUserLocationFromBrowser,
  sortChaptersByDistance,
  type UserLocation,
} from 'utils/geolocationUtils'

describe('geolocationUtils', () => {
  describe('calculateDistance', () => {
    it('returns 0 when source and destination coordinates are identical', () => {
      expect(calculateDistance(51.5074, -0.1278, 51.5074, -0.1278)).toBe(0)
    })

    it('computes the distance in kilometers between two known coordinates', () => {
      // London to Paris is approximately 343.56 km.
      expect(calculateDistance(51.5074, -0.1278, 48.8566, 2.3522)).toBeCloseTo(343.56, 1)
    })

    it('returns the same distance regardless of coordinate order', () => {
      const forward = calculateDistance(40.7128, -74.006, 34.0522, -118.2437)
      const reverse = calculateDistance(34.0522, -118.2437, 40.7128, -74.006)

      expect(forward).toBeCloseTo(reverse, 10)
    })

    it('returns roughly 111.19 km for one degree of longitude at the equator', () => {
      expect(calculateDistance(0, 0, 0, 1)).toBeCloseTo(111.19, 1)
    })

    it('handles coordinates that cross the antimeridian', () => {
      expect(calculateDistance(0, 179, 0, -179)).toBeCloseTo(222.39, 1)
    })
  })

  describe('getUserLocationFromBrowser', () => {
    const originalGeolocation = navigator.geolocation

    const setGeolocation = (geolocation: unknown) => {
      Object.defineProperty(navigator, 'geolocation', {
        configurable: true,
        value: geolocation,
      })
    }

    afterEach(() => {
      setGeolocation(originalGeolocation)
      jest.restoreAllMocks()
    })

    it('resolves to the browser coordinates when the position request succeeds', async () => {
      const getCurrentPosition = jest.fn((success: (position: GeolocationPosition) => void) => {
        success({ coords: { latitude: 52.52, longitude: 13.405 } } as GeolocationPosition)
      })
      setGeolocation({ getCurrentPosition })

      await expect(getUserLocationFromBrowser()).resolves.toEqual({
        latitude: 52.52,
        longitude: 13.405,
      })
      expect(getCurrentPosition).toHaveBeenCalledWith(expect.any(Function), expect.any(Function), {
        enableHighAccuracy: false,
        timeout: 10000,
        maximumAge: 0,
      })
    })

    it('resolves to null and logs a warning when the geolocation API is unavailable', async () => {
      setGeolocation(undefined)
      const warnSpy = jest.spyOn(console, 'warn').mockImplementation(() => {})

      await expect(getUserLocationFromBrowser()).resolves.toBeNull()
      expect(warnSpy).toHaveBeenCalledWith('Geolocation API not supported')
    })

    it('resolves to null and logs a warning when the position request fails', async () => {
      const warnSpy = jest.spyOn(console, 'warn').mockImplementation(() => {})
      const getCurrentPosition = jest.fn(
        (
          _success: (position: GeolocationPosition) => void,
          error: (error: GeolocationPositionError) => void
        ) => {
          error({ message: 'User denied Geolocation' } as GeolocationPositionError)
        }
      )
      setGeolocation({ getCurrentPosition })

      await expect(getUserLocationFromBrowser()).resolves.toBeNull()
      expect(warnSpy).toHaveBeenCalledWith('Browser geolocation error:', 'User denied Geolocation')
    })
  })

  describe('sortChaptersByDistance', () => {
    const userLocation: UserLocation = { latitude: 51.5074, longitude: -0.1278 }

    it('attaches distance to chapters and sorts them in ascending order', () => {
      const chapters = [
        { name: 'New York', _geoloc: { lat: 40.7128, lng: -74.006 } },
        { name: 'London', _geoloc: { lat: 51.5074, lng: -0.1278 } },
        { name: 'Paris', _geoloc: { lat: 48.8566, lng: 2.3522 } },
      ]

      const result = sortChaptersByDistance(chapters, userLocation)

      expect(result.map((chapter) => chapter.name)).toEqual(['London', 'Paris', 'New York'])
      expect(result[0].distance).toBe(0)
      expect(result[1].distance).toBeCloseTo(343.56, 1)
      expect(result[2].distance).toBeCloseTo(5570.22, 1)
    })

    it('falls back to the geoLocation field when _geoloc is missing', () => {
      const chapters = [{ name: 'Paris', geoLocation: { lat: 48.8566, lng: 2.3522 } }]

      const [chapter] = sortChaptersByDistance(chapters, userLocation)

      expect(chapter.distance).toBeCloseTo(343.56, 1)
    })

    it('falls back to the geoLocation field when _geoloc coordinates are null', () => {
      const chapters = [
        {
          name: 'Paris',
          _geoloc: { lat: null, lng: null },
          geoLocation: { lat: 48.8566, lng: 2.3522 },
        },
      ]

      const [chapter] = sortChaptersByDistance(chapters, userLocation)

      expect(chapter.distance).toBeCloseTo(343.56, 1)
    })

    it('prefers _geoloc coordinates over geoLocation coordinates', () => {
      const chapters = [
        {
          name: 'Paris',
          _geoloc: { lat: 48.8566, lng: 2.3522 },
          geoLocation: { lat: 0, lng: 0 },
        },
      ]

      const [chapter] = sortChaptersByDistance(chapters, userLocation)

      expect(chapter.distance).toBeCloseTo(343.56, 1)
    })

    it('keeps valid chapters whose coordinates are zero', () => {
      const chapters = [{ name: 'Null Island', _geoloc: { lat: 0, lng: 0 } }]

      const [chapter] = sortChaptersByDistance(chapters, userLocation)

      expect(chapter.distance).toBeCloseTo(calculateDistance(51.5074, -0.1278, 0, 0), 5)
    })

    it('returns an empty array when there are no chapters', () => {
      expect(sortChaptersByDistance([], userLocation)).toEqual([])
    })

    it('does not mutate the input chapters and preserves their fields', () => {
      const chapters = [
        {
          name: 'London',
          url: 'https://owasp.org/london',
          _geoloc: { lat: 51.5074, lng: -0.1278 },
        },
      ]

      const [result] = sortChaptersByDistance(chapters, userLocation)

      expect(result).toMatchObject({
        name: 'London',
        url: 'https://owasp.org/london',
        distance: 0,
      })
      expect(chapters[0]).not.toHaveProperty('distance')
    })

    it('filters out chapters with missing or non-numeric coordinates', () => {
      const chapters = [
        { name: 'Valid', _geoloc: { lat: 51.5074, lng: -0.1278 } },
        { name: 'Missing coordinates' },
        { name: 'Missing latitude', _geoloc: { lng: -0.1278 } },
        { name: 'Missing longitude', _geoloc: { lat: 51.5074 } },
        { name: 'String coordinates', _geoloc: { lat: '51.5074', lng: '-0.1278' } },
        { name: 'Null coordinates', _geoloc: { lat: null, lng: null } },
      ]

      const result = sortChaptersByDistance(chapters, userLocation)

      expect(result).toHaveLength(1)
      expect(result[0].name).toBe('Valid')
    })
  })
})
