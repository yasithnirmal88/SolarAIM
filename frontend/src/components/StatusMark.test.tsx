import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { MarkShape, StatusMark, severityMark } from './StatusMark.tsx'

describe('priority markers', () => {
  it('draws the same numbered square for every priority, only the colour differs', () => {
    const shapes = (['p1', 'p2', 'p3'] as const).map((kind) => {
      const { container } = render(<MarkShape kind={kind} />)
      const svg = container.querySelector('svg')
      return {
        kind,
        rects: svg?.querySelectorAll('rect').length,
        polygons: svg?.querySelectorAll('polygon').length,
        numeral: svg?.querySelector('text')?.textContent,
        fill: svg?.querySelector('rect')?.getAttribute('fill'),
      }
    })
    expect(shapes).toEqual([
      { kind: 'p1', rects: 1, polygons: 0, numeral: '1', fill: 'var(--aim-p1)' },
      { kind: 'p2', rects: 1, polygons: 0, numeral: '2', fill: 'var(--aim-p2)' },
      { kind: 'p3', rects: 1, polygons: 0, numeral: '3', fill: 'var(--aim-p3)' },
    ])
  })

  it('keeps the text label next to the marker', () => {
    const { getByText, container } = render(<StatusMark kind={severityMark('medium')}>Medium: 1</StatusMark>)
    expect(getByText('Medium: 1')).toBeInTheDocument()
    expect(container.querySelector('[data-mark="p2"] rect')).not.toBeNull()
  })
})
