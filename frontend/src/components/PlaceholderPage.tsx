import { Title } from '@mantine/core'

interface PlaceholderPageProps {
  readonly title: string
}

export function PlaceholderPage({ title }: PlaceholderPageProps) {
  return <Title order={1}>{title}</Title>
}
