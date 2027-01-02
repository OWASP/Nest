import clsx from 'clsx'
import { FaChartLine, FaCode, FaCodeBranch, FaExclamationCircle, FaTag } from 'react-icons/fa'
import type { ContributionStats as ContributionStatsType } from 'utils/contributionDataUtils'

interface ContributionStatsProps {
  readonly title: string
  readonly stats?: ContributionStatsType
}

export default function ContributionStats({ title, stats }: Readonly<ContributionStatsProps>) {
  const hasReleases = typeof stats?.releases === 'number'
  const formatNumber = (value?: number) => {
    return typeof value === 'number' ? value.toLocaleString() : '0'
  }

  return (
    <section aria-labelledby="contribution-stats-title" className="flow-root">
      <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold text-gray-800 sm:text-xl md:text-2xl dark:text-gray-200">
        <FaChartLine className="h-5 w-5 shrink-0 text-gray-600 sm:h-6 sm:w-6 dark:text-gray-400" />
        {title}
      </h2>
      <div
        className={clsx(
          'mb-6 grid grid-cols-2 gap-4 wrap-anywhere max-sm:gap-x-2',
          hasReleases ? 'max-md:justify-items-center md:grid-cols-5' : 'sm:grid-cols-4'
        )}
      >
        <div className="flex items-center gap-2">
          <FaCode className="h-5 w-5 shrink-0 text-gray-600 dark:text-gray-400" />
          <div>
            <p className="text-xs font-medium text-gray-500 sm:text-sm dark:text-gray-400">
              Commits
            </p>
            <p className="text-base font-bold text-gray-900 sm:text-lg dark:text-white">
              {formatNumber(stats?.commits)}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <FaCodeBranch className="h-5 w-5 shrink-0 text-gray-600 dark:text-gray-400" />
          <div>
            <p className="text-xs font-medium text-gray-500 sm:text-sm dark:text-gray-400">PRs</p>
            <p className="text-base font-bold text-gray-900 sm:text-lg dark:text-white">
              {formatNumber(stats?.pullRequests)}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <FaExclamationCircle className="h-5 w-5 shrink-0 text-gray-600 dark:text-gray-400" />
          <div>
            <p className="text-xs font-medium text-gray-500 sm:text-sm dark:text-gray-400">
              Issues
            </p>
            <p className="text-base font-bold text-gray-900 sm:text-lg dark:text-white">
              {formatNumber(stats?.issues)}
            </p>
          </div>
        </div>
        {hasReleases && (
          <div className="flex items-center gap-2">
            <FaTag className="h-5 w-5 shrink-0 text-gray-600 dark:text-gray-400" />
            <div>
              <p className="text-xs font-medium text-gray-500 sm:text-sm dark:text-gray-400">
                Releases
              </p>
              <p className="text-base font-bold text-gray-900 sm:text-lg dark:text-white">
                {formatNumber(stats.releases)}
              </p>
            </div>
          </div>
        )}
        <div
          className={clsx(
            'flex items-center gap-x-2',
            hasReleases && 'max-md:col-span-full max-md:grid max-md:text-center'
          )}
        >
          <FaCodeBranch className="h-5 w-5 shrink-0 text-gray-600 dark:text-gray-400" />
          <div className={hasReleases ? 'max-md:contents' : undefined}>
            <p className="col-span-2 row-start-1 text-xs font-medium text-gray-500 sm:text-sm dark:text-gray-400">
              Total
            </p>
            <p className="text-base font-bold text-gray-900 sm:text-lg dark:text-white">
              {formatNumber(stats?.total)}
            </p>
          </div>
        </div>
      </div>
    </section>
  )
}
