// English presentation for fixed demo identities and store taxonomy.
// API IDs and product names keep their source values.
const PEOPLE = {
  mikyung: ['Mi-kyung Jung', 'A parent of two who buys familiar items regularly and watches rising prices.'],
  sujin: ['Su-jin Han', 'A weekend shopper who actively looks for discounts and alternatives.'],
  eunyoung: ['Eun-young Park', 'A careful shopper who compares quantities and unit prices.'],
  hyewon: ['Hye-won Choi', 'A working professional with little time to shop, often choosing easy meals.'],
  seoyoung: ['Seo-young Yoon', 'Shops often and prefers smaller packs in the quantities she needs.'],
};

export const personName = (person) => PEOPLE[person?.id]?.[0] ?? person?.name ?? '';
export const personSummary = (person) => PEOPLE[person?.id]?.[1] ?? person?.summary ?? '';
const PATTERNS = {
  mikyung: 'Regular purchases, sensitive to rising prices',
  sujin: 'Regular shopping, always looking for discounts',
  eunyoung: 'Compares prices and stores',
  hyewon: 'Short on time',
  seoyoung: 'Frequent small purchases',
};
export const personPattern = (person) => PATTERNS[person?.id] ?? person?.pattern ?? '';

const CATEGORIES = {
  '김치, 국, 반찬': 'Kimchi, soups & sides',
  '밥, 면, 간편식': 'Rice, noodles & ready meals',
  '신선, 육류': 'Fresh food & meat',
  '양념, 식자재': 'Seasonings & ingredients',
  '간식, 음료': 'Snacks & drinks',
  '건강, 아기': 'Health & baby',
  '선물, 기타': 'Gifts & more',
  '양념 · 소스 · 오일': 'Seasonings, sauces & oils',
  '간식 · 베이커리 · 시리얼': 'Snacks, bakery & cereal',
  '음료 · 생수 · 유제품': 'Drinks, water & dairy',
  '국 · 반찬 · 메인요리': 'Soups, sides & main dishes',
  '햇반 · 볶음밥 · 죽': 'Rice, fried rice & porridge',
  '식자재': 'Ingredients',
  '건강식품': 'Health foods',
  '스팸 · 닭가슴살 · 햄': 'Spam, chicken breast & ham',
  '계란 · 정육 · 수산': 'Eggs, meat & seafood',
  '치킨 · 피자 · 분식': 'Chicken, pizza & Korean street food',
  '면요리 · 라면 · 국수': 'Noodles & instant noodles',
  '만두': 'Dumplings',
  '선물세트': 'Gift sets',
  '김치': 'Kimchi',
  '과일 · 채소': 'Fruit & vegetables',
  '분유 · 이유식': 'Formula & baby food',
  '냉동식품': 'Frozen foods',
  '카페': 'Coffee & café',
  '베이킹': 'Baking',
  '육가공': 'Processed meat',
  '양념/소스/가루/오일': 'Seasonings, sauces, powders & oils',
  '음료/생수/시럽': 'Drinks, water & syrups',
  '신선식품': 'Fresh food',
  '간식': 'Snacks',
  '국/김치/김/반찬/두부': 'Soups, kimchi, seaweed, sides & tofu',
};

export const categoryName = (value) => CATEGORIES[value] ?? value;

// The products featured on the five demo home screens. These are display names;
// API requests and catalogue matching continue to use the original names and IDs.
const PRODUCTS = {
  '비비고 포기배추김치 900g': 'Bibigo Napa Cabbage Kimchi 900 g',
  '비비고 포기배추김치 1.8Kg': 'Bibigo Napa Cabbage Kimchi 1.8 kg',
  '비비고 재래김 4g × 12봉': 'Bibigo Roasted Seaweed, 12 × 4 g',
  '비비고 꽉찬 왕만두 고기 1.05kg': 'Bibigo Extra-Filled King Meat Dumplings 1.05 kg',
  '크레잇 전문점 고기왕만두 1.4kg': 'Create King Meat Dumplings 1.4 kg',
  '비비고 두부듬뿍 된장찌개 460g': 'Bibigo Soybean Paste Stew with Tofu 460 g',
  '백설 찹쌀 호떡믹스 400g': 'Beksul Sweet Pancake Mix with Glutinous Rice 400 g',
  '비비고 수제 진한 고기만두 327g': 'Bibigo Handmade Meat Dumplings 327 g',
  '비비고 진한고기만두 655g': 'Bibigo Meat Dumplings 655 g',
  '비비고 썰은배추김치 1.8kg': 'Bibigo Sliced Napa Cabbage Kimchi 1.8 kg',
  '해찬들 물로만 끓여도 깊고진한 차돌 된장찌개 양념 450g': 'Haechandle Beef Brisket Soybean Paste Stew Seasoning 450 g',
  '해찬들 새콤달콤 초고추장 300g(튜브형)': 'Haechandle Sweet and Tangy Chili Paste 300 g Tube',
  '미정당 국산쌀 떡국떡 1kg': 'Mijeongdang Korean Rice Cake Slices 1 kg',
  '더건강한 저당 닭가슴살 데리야끼맛 120g': 'The Healthier Low-Sugar Teriyaki Chicken Breast 120 g',
  '더건강한 닭가슴살 큐브 80g': 'The Healthier Chicken Breast Cubes 80 g',
  '더건강한 닭가슴살 통살페퍼800g': 'The Healthier Pepper Chicken Breast 800 g',
  '크레잇 실속 물만두 1kg': 'Create Boiled Dumplings 1 kg',
  '백설 유기농 갈색설탕 1kg': 'Beksul Organic Brown Sugar 1 kg',
  '삼호 부산어묵 골드사각 200g': 'Samho Busan Fish Cakes 200 g',
  'CJ 가쓰오우동 933.2g(4인분)': 'CJ Bonito Udon, 4 Servings (933.2 g)',
  '비비고 윤주모 셰프 황태국 200g': 'Bibigo Chef Yoon’s Dried Pollock Soup 200 g',
  '햇반 동지팥죽 420g': 'Hetbahn Red Bean Porridge 420 g',
  '더건강한 닭가슴살 소시지 청양고추 80g': 'The Healthier Chicken Breast Sausage with Hot Peppers 80 g',
  '맥스봉 빅소시지 150g': 'Maxbong Jumbo Sausage 150 g',
  '칸쵸 단팥 호빵 372g, 4입 × 4개': 'Kancho Sweet Red Bean Steamed Buns, 4 Packs of 4',
  '햇반 210g × 8개': 'Hetbahn Cooked Rice, 8 × 210 g',
};
export const productName = (name) => PRODUCTS[name] ?? name;
