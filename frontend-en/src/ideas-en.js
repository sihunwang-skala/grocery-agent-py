// English presentation copy for the Korean demo commands. The `say` field remains
// the tested Korean command sent to the agent; `prompt` is what visitors read.
const copy = [
  ['Shopping', [
    ['Plan this week’s groceries', 'Build a list from items you may need to buy again.', 'Plan my groceries for this week'],
    ['Add my usual groceries', 'Start with the products you buy regularly.', 'Add my usual groceries'],
    ['See what I may need soon', 'Find items likely to be due within a week.', 'What might I run out of soon?'],
    ['Look ahead to next week', 'Check what may be due within two weeks.', 'What might I need next week?'],
    ['When will I need this again?', 'Estimate from this product’s purchase cycle.', 'When might I need {product} again?'],
    ['Check seasonal favorites', 'Review products you bought around this time last year.', 'Include seasonal products'],
    ['Find something worth trying', 'Browse a few products you might like.', 'What would you recommend?'],
    ['Add shopping to Google Calendar', 'Open a calendar event for Saturday’s shopping trip.', 'Add shopping to my calendar'],
    ['Check nutrition information', 'See reference values from Open Food Facts.', 'Show nutrition information for dumplings'],
    ['Plan for guests', 'Ask whether to adjust quantities for extra diners.', 'We have guests coming this week'],
    ['Shop for the kids', 'Put the children’s items first.', 'Prioritize groceries for the kids'],
  ]],
  ['My list', [
    ['Add a product', 'Choose a familiar product or find one in the store.', 'Add {product}'],
    ['Add a specific quantity', 'Tell me how many you need.', 'Add {quantity} of {product}'],
    ['Remove a product', 'Take it off the list and update the total.', 'Remove {product}'],
    ['Show my list', 'See each item, its price, and the total.', 'Show my shopping list'],
    ['Check the total', 'Get the current cost at a glance.', 'How much is my list?'],
    ['Finish this list', 'Review the list and wrap up. No payment is made.', 'Finish this shopping list'],
  ]],
  ['Save money', [
    ['Shop within a budget', 'Prioritize essentials and set the rest aside.', 'Keep my groceries under {amount}'],
    ['Set a budget', 'See how far your list is above or below it.', 'Set my shopping budget to {amount}'],
    ['Spend less on groceries', 'Explore a 10% or 20% reduction.', 'I want to spend less on groceries'],
    ['Cut this list by 10%', 'Aim below your usual total.', 'Spend 10% less than usual'],
    ['Find less expensive options', 'Check alternatives to your usual products.', 'Find cheaper alternatives'],
    ['Find a cheaper version', 'Compare package size and unit price.', 'Find a cheaper alternative to {product}'],
    ['Skip bulk packs', 'Leave large packages out of this list.', 'Leave out bulk packs'],
    ['Handle rising prices', 'Look for alternatives when your usual items cost more.', 'Find alternatives to items that went up in price'],
    ['Should I buy ahead?', 'Recommend early purchases only when an item is due soon.', 'Should I buy ahead because prices rose?'],
  ]],
  ['Prices', [
    ['See what costs more', 'Compare previous purchase prices with today’s prices.', 'Which items cost more than last time?'],
    ['Check the current price', 'See today’s price beside your last purchase price.', 'How much is {product} now?'],
    ['Check a price increase', 'See whether the price changed and by how much.', 'Has {product} gone up in price?'],
    ['Compare a product', 'See alternatives and their price differences.', 'Compare {product}'],
    ['Explore store products', 'Find available products in a category.', 'What {product} options are available?'],
  ]],
  ['Purchase history', [
    ['Review my spending', 'See monthly totals and the days you shopped.', 'Show spending over the last {months} months'],
    ['This month’s spending', 'See what you have spent so far this month.', 'How much have I spent this month?'],
    ['Most purchased products', 'Rank recent purchases by frequency.', 'What did I buy most often in the last {months} months?'],
    ['Top products this year', 'Rank this year’s products by purchase count.', 'What have I bought most often this year?'],
    ['Around this time last year', 'See purchases from a month either side of today’s date last year.', 'What did I buy around this time last year?'],
    ['Count last year’s purchases', 'Check how often you bought one product around this time.', 'How often did I buy {product} around this time last year?'],
    ['Count recent purchases', 'Choose a product and time period.', 'How often did I buy {product} in the last {months} months?'],
    ['How often do I buy it?', 'See the usual interval and last purchase.', 'How often do I buy {product}?'],
    ['When did I last buy it?', 'Check the most recent purchase date.', 'When did I last buy {product}?'],
  ]],
  ['Preferences', [
    ['Skip it this week', 'Consider it again next time.', 'Skip {product} this week'],
    ['Exclude a brand', 'Apply this choice to future recommendations.', 'Exclude {brand} from future lists'],
    ['Keep my usual brands', 'Avoid swapping the brands you normally buy.', 'Keep my usual brands'],
    ['Keep the kids’ brands', 'Leave children’s products as they are.', 'Keep my usual brands for the kids’ items'],
    ['That was too much', 'Reduce the quantity and avoid larger packs.', 'Last time, {product} was too much'],
    ['I prefer larger packs', 'Show larger packages in future.', 'I prefer a larger pack of {product}'],
    ['Keep this item as it is', 'Leave this product on the list unchanged.', 'Keep {product} as it is'],
    ['Why is this on my list?', 'See which purchase records informed the suggestion.', 'Why did you add {product}?'],
  ]],
];

export const englishIdeas = (groups) => groups.map(([key, ideas], groupIndex) => [
  copy[groupIndex][0],
  ideas.map((idea, index) => {
    const [title, text, prompt] = copy[groupIndex][1][index];
    return { ...idea, title, text, prompt };
  }),
]);
