// What the customer pays now and what they save for the same amount are different numbers.
// The list holds the usual product, the one the card is headed by. A recommendation goes in when tapped.
export const defaultPick = (item) => ({ included: item.decision !== 'NO_ACTION' && item.buyNow !== false, quantity: item.quantity, substitute: false });
// An answer that was asked to spend less may swap for something cheaper, never for something dearer.
export const swapAsAnswered = (item) => item.decision === 'SUBSTITUTE' && Boolean(item.alternative) && item.alternative.price < item.original.price;

export function totals(items, picks) {
  let total = 0;
  let baseline = 0;
  let sameAmountSaving = 0;
  for (const item of items) {
    const pick = picks[item.original.productId] ?? defaultPick(item);
    if (!pick.included) continue;
    const alternative = pick.substitute ? item.alternative : null;
    total += (alternative ?? item.original).price * pick.quantity;
    baseline += item.original.price * pick.quantity;
    if (alternative) sameAmountSaving += (alternative.estimatedSavingPerPurchase ?? 0) * pick.quantity;
  }
  // payDifference > 0 means this order costs more than buying the usual products.
  return { total, payDifference: total - baseline, sameAmountSaving };
}
