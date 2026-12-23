import { gql } from '@apollo/client'

export const GET_MODULE_MENTEE_DETAILS = gql`
  query GetModuleMenteeDetails(
    $programKey: String!
    $moduleKey: String!
    $menteeKey: String!
    $limit: Int!
    $offset: Int!
    $status: MenteeIssueStatus
    $deadlineCategory: MenteeIssueDeadlineCategory
  ) {
    getMenteeDetails(programKey: $programKey, moduleKey: $moduleKey, menteeKey: $menteeKey) {
      id
      login
      name
      avatarUrl
      bio
      experienceLevel
      domains
      tags
    }
    getMenteeModuleIssuesPage(
      programKey: $programKey
      moduleKey: $moduleKey
      menteeKey: $menteeKey
      limit: $limit
      offset: $offset
      status: $status
      deadlineCategory: $deadlineCategory
    ) {
      matchingCount
      openCount
      closedCount
      items {
        taskDeadline
        issue {
          id
          number
          title
          state
          isMerged
          labels
          assignees {
            login
            name
            avatarUrl
          }
          url
        }
      }
    }
  }
`
