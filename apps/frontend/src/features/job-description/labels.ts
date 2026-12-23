/** 職責權重合計的提示；不是 100% 仍可保存，因此只說明差多少。 */
export function dutyWeightSummary(total: number): string {
  if (total === 100) return '權重合計 100%';
  return total < 100
    ? `權重合計 ${String(total)}%，還差 ${String(100 - total)}%`
    : `權重合計 ${String(total)}%，超過 ${String(total - 100)}%`;
}
