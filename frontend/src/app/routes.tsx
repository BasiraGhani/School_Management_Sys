import type { RouteObject } from 'react-router'

import { AppShell } from '@/app/layouts/AppShell'
import { NotFoundPage } from '@/app/pages/NotFoundPage'
import { DashboardPage } from '@/features/dashboard/pages/DashboardPage'

export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
