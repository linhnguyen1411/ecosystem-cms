import type { Property } from '../types';
import { classifyListingArea, matchListingArea } from '../features/listings/locationTaxonomy';
import { TOOL_BASE, TOOL_DEFS, TOOL_GROUPS } from '../features/tools/toolCatalog';

/**
 * Pillar–cluster IA (domain comes from siteConfig).
 *
 * Flagship: Nam Hòa Xuân (nhà đất lẻ Nam Đà Nẵng). Every entry here is the single
 * source for page copy, price data (dated + sourced), FAQ, map, CTA, listing
 * criteria and the indexability gate. Routes, sitemap, SSR noindex and the admin
 * editor all read from this module.
 */

export type PillarKind =
  | 'pillar'
  | 'cluster'
  | 'price'
  | 'area'
  | 'area-hub'
  | 'project'
  | 'comparison'
  | 'rental'
  | 'knowledge'
  | 'tool';

export type PillarPath = string;

export interface PillarSection {
  id: string;
  title: string;
  paragraphs: string[];
  bullets?: string[];
}

export interface PillarFaq {
  question: string;
  answer: string;
}

export interface PillarPriceStat {
  label: string;
  value: string;
  note?: string;
}

export interface PillarPriceBlock {
  /** Real survey/update date (YYYY-MM-DD) — never "today" at render time. */
  asOf: string;
  /** Who collected the numbers. Required so price tables stay auditable. */
  source: string;
  stats: PillarPriceStat[];
  note?: string;
}

export interface PillarCta {
  label: string;
  href: string;
  budget: string;
  description: string;
}

export interface PillarListingCriteria {
  /** Canonical area values from LISTING_AREAS (nam-hoa-xuan, hoa-xuan, …). */
  areas?: string[];
  types?: Property['type'][];
  typeIncludes?: string;
  projectAny?: string[];
  keywordAny?: string[];
  transaction?: 'Bán' | 'Cho thuê';
  /** Inclusive price window in tỷ. */
  priceRange?: [number, number];
}

export interface PillarPageDef {
  id: string;
  path: PillarPath;
  kind: PillarKind;
  parentPath?: PillarPath;
  /** H1 / editorial name. */
  title: string;
  metaTitle: string;
  metaDescription: string;
  primaryKeyword: string;
  eyebrow: string;
  intro: string;
  sections: PillarSection[];
  highlights: string[];
  faqs: PillarFaq[];
  priceBlock?: PillarPriceBlock;
  map?: { lat: number; lng: number; zoom?: number; label: string };
  listingCriteria?: PillarListingCriteria;
  ctas: PillarCta[];
  relatedPaths: PillarPath[];
  catalogHref?: string;
  /** Listing combos index only when this many available listings exist. */
  minListingsForIndex: number;
  /** False would force noindex regardless of inventory (kept explicit). */
  uniqueContent: boolean;
  /** Utility calculator id rendered by the tools template. */
  toolId?: string;
  /** Extra crumb between home and the page (e.g. Khu vực). */
  ancestors?: { name: string; path: string }[];
}

const PRICE_SOURCE =
  'Tổng hợp tin đăng công khai trên House & Life, đối chiếu khảo sát giao dịch thực tế tháng 11/2026';
const PRICE_AS_OF = '2026-11-30';

const NAM_HOA_XUAN_MAP = { lat: 16.0185, lng: 108.221, zoom: 14, label: 'Nam Hòa Xuân, Cẩm Lệ, Đà Nẵng' };

export const PILLAR_PAGES: PillarPageDef[] = [
  {
    id: 'nam-hoa-xuan',
    path: '/nam-hoa-xuan',
    kind: 'pillar',
    title: 'Nam Hòa Xuân — thị trường nhà phố & đất nền trọng tâm',
    metaTitle: 'Nam Hòa Xuân: nhà phố, đất nền & giá đất 2026 | House & Life',
    metaDescription:
      'Nam Hòa Xuân Đà Nẵng: phân khu, đường lớn, giá đất theo mặt tiền, pháp lý sổ hồng và chiến lược mua nhà phố – đất nền theo ngân sách 3–15 tỷ.',
    primaryKeyword: 'nam hòa xuân',
    eyebrow: 'Pillar trung tâm · Nhà đất lẻ Nam Đà Nẵng',
    intro:
      'Nam Hòa Xuân là vùng lõi của khu đô thị Hòa Xuân (Cẩm Lệ, Đà Nẵng): quỹ đất nền và nhà phố đã hình thành, đường nội khu đồng bộ, dân cư ở thực tăng nhanh. Đây là nơi House & Life tập trung phần lớn nguồn hàng nhà đất lẻ — nơi giá trị nằm ở vị trí mặt tiền, chiều ngang lô và pháp lý sổ hồng riêng chứ không chỉ ở diện tích.',
    sections: [
      {
        id: 'vi-sao',
        title: 'Vì sao Nam Hòa Xuân là thị trường trọng tâm',
        paragraphs: [
          'Khu đô thị Hòa Xuân có quy hoạch ô bàn cờ, hạ tầng điện – nước – thoát nước hoàn chỉnh và kết nối trực tiếp qua cầu Nguyễn Tri Phương, cầu Cẩm Lệ về trung tâm. Nam Hòa Xuân là phần tiếp giáp sông Cẩm Lệ và các trục lớn như Võ Chí Công, Trần Đình Tri, Nguyễn Phước Lan.',
          'Nhà đất lẻ tại đây phù hợp cả nhu cầu ở thực lẫn tích sản 3–7 năm: nguồn cung đất nền có hạn, nhà phố xây sẵn cho thuê được ngay, và mặt bằng giá vẫn thấp hơn các quận lõi nên dư địa tăng theo hạ tầng còn lớn.',
        ],
        bullets: [
          'Quy hoạch đồng bộ, đường nội khu thường 7,5m – 15m, nhiều trục 23m.',
          'Sổ hồng riêng phổ biến; đất ở lâu dài, không phải đất nông nghiệp chờ chuyển đổi.',
          'Nguồn hàng nhà đất lẻ dồi dào, dễ so sánh giá theo từng block và từng con đường.',
          'Thanh khoản cho thuê nhà phố ổn định nhờ dân cư và trường học lân cận.',
        ],
      },
      {
        id: 'phan-khu',
        title: 'Đọc phân khu và chọn đường trước khi chọn lô',
        paragraphs: [
          'Giá Nam Hòa Xuân chênh nhau rõ theo chiều ngang lô và loại đường. Lô 5m ngang thường dễ bán hơn lô 4m; lô góc hai mặt tiền có giá cao hơn 15–30% nhưng thanh khoản chậm hơn khi thị trường yếu. Với nhà phố, chiều ngang từ 5m trở lên mới thuận kinh doanh và cho thuê nguyên căn.',
          'Nên đi thực địa theo đúng thứ tự: trục chính → đường nhánh → block → lô. Ghi lại hướng, khoảng cách tới công viên/trường học, tình trạng ngập cục bộ sau mưa lớn và quy hoạch treo nếu có. Những dữ liệu này quan trọng hơn bảng giá chung.',
        ],
      },
      {
        id: 'phap-ly',
        title: 'Pháp lý và các bước kiểm tra trước khi cọc',
        paragraphs: [
          'Phần lớn sản phẩm Nam Hòa Xuân đã có sổ hồng riêng, nhưng vẫn cần đối chiếu hiện trạng với giấy chứng nhận: diện tích đất, diện tích sàn xây dựng, số tầng, chỉ giới xây dựng. Với nhà phố xây thô hoàn thiện, kiểm tra giấy phép xây dựng và biên bản nghiệm thu.',
          'Quy trình tối thiểu: kiểm tra quy hoạch 1/500 → đối chiếu sổ → xác minh chủ sở hữu và tình trạng thế chấp → công chứng hợp đồng đặt cọc có điều khoản hoàn cọc → thanh toán theo tiến độ sang tên. Không chuyển tiền trước khi có thông tin chủ sở hữu và tình trạng pháp lý rõ ràng.',
        ],
        bullets: [
          'Ưu tiên sổ hồng riêng, đất ở lâu dài (ODT).',
          'Kiểm tra nợ thuế đất, phí quản lý và các khoản đóng góp hạ tầng còn tồn.',
          'Với nhà xây mới: yêu cầu bản vẽ hoàn công và giấy phép xây dựng.',
        ],
      },
      {
        id: 'ngan-sach',
        title: 'Chiến lược mua theo ngân sách 3 – 15 tỷ',
        paragraphs: [
          'Dưới 4 tỷ: ưu tiên đất nền lô 4–5m ngang ở đường nhánh hoặc nhà phố cũ cần sửa. Mục tiêu là giữ được pháp lý sạch và khả năng thanh khoản thay vì chạy theo lô quá lớn.',
          '4–8 tỷ: đây là dải tập trung nhất của Nam Hòa Xuân. Có thể chọn đất nền đường 7,5m–11,5m hoặc nhà phố 3 tầng đã hoàn thiện. Nên so sánh giá/m² đất và giá/m² sàn để tránh trả cao cho phần xây dựng.',
          'Trên 8 tỷ: ưu tiên lô góc, mặt tiền đường lớn hoặc nhà phố kinh doanh. Nhóm này cần thời gian nắm giữ dài hơn, nên chỉ vào khi dòng tiền cho thuê hoặc nhu cầu ở thực thực sự phù hợp.',
        ],
      },
    ],
    highlights: [
      'Quy hoạch bàn cờ, hạ tầng hoàn chỉnh',
      'Đất ở lâu dài, sổ hồng riêng phổ biến',
      'Nhà phố cho thuê được ngay',
      'Dư địa tăng giá theo hạ tầng Nam Đà Nẵng',
    ],
    faqs: [
      {
        question: 'Nam Hòa Xuân khác Hòa Xuân ở điểm nào?',
        answer:
          'Hòa Xuân là tên khu đô thị rộng; Nam Hòa Xuân là phần phía nam, giáp sông Cẩm Lệ và các trục Võ Chí Công – Trần Đình Tri. Giá và tính thanh khoản ở Nam Hòa Xuân thường cao hơn phần phía bắc nhờ vị trí và hạ tầng.',
      },
      {
        question: 'Mua đất nền Nam Hòa Xuân có cần kiểm tra quy hoạch 1/500 không?',
        answer:
          'Có. Quy hoạch 1/500 cho biết chức năng đất, chỉ giới xây dựng và hệ số sử dụng đất. Đối chiếu quy hoạch với sổ hồng giúp phát hiện lô đất nằm trong hành lang hạ tầng hoặc bị điều chỉnh mục đích.',
      },
      {
        question: 'Nhà phố Nam Hòa Xuân cho thuê được bao nhiêu?',
        answer:
          'Nhà phố hoàn thiện 3 tầng tại Nam Hòa Xuân thường cho thuê nguyên căn ở mức phổ biến 10–20 triệu/tháng tùy đường và diện tích; mặt tiền kinh doanh tốt có thể cao hơn. Con số thực tế phụ thuộc vào vị trí và tình trạng nhà.',
      },
      {
        question: 'Ngân sách 3–4 tỷ có mua được nhà đất Nam Hòa Xuân không?',
        answer:
          'Có, nhưng chủ yếu là đất nền lô nhỏ ở đường nhánh hoặc nhà phố cũ. Với ngân sách này nên ưu tiên pháp lý rõ ràng và khả năng thanh khoản hơn là diện tích lớn.',
      },
      {
        question: 'House & Life có hỗ trợ thẩm định trước khi cọc không?',
        answer:
          'Có. Đội ngũ kiểm tra quy hoạch, đối chiếu sổ, xác minh hiện trạng và lập bảng so sánh giá theo đường trước khi khách quyết định đặt cọc.',
      },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: 'Đất nền 100m², đường 7,5m', value: '3,3 – 4,6 tỷ', note: 'Phổ biến 33–46 triệu/m²' },
        { label: 'Đất nền 100m², đường 23m', value: '6,0 – 9,0 tỷ', note: 'Tùy vị trí và chiều ngang' },
        { label: 'Nhà phố 3 tầng 100m²', value: '4,8 – 7,2 tỷ', note: 'Hoàn thiện, sổ hồng riêng' },
        { label: 'Lô góc 2 mặt tiền', value: 'Cao hơn 15–30%', note: 'So với lô cùng đường' },
      ],
      note:
        'Khoảng giá tham chiếu theo mặt bằng tin đang bán, không phải giá giao dịch chốt. Giá thực tế thay đổi theo block, hướng và tình trạng nhà.',
    },
    map: NAM_HOA_XUAN_MAP,
    listingCriteria: { areas: ['nam-hoa-xuan'], transaction: 'Bán' },
    ctas: [
      {
        label: 'Đất nền 3–5 tỷ',
        href: '/nam-hoa-xuan/dat-nen?price=3to5',
        budget: '3–5 tỷ',
        description: 'Lô 4–5m ngang, đường nội khu, ưu tiên sổ hồng riêng.',
      },
      {
        label: 'Nhà phố 5–10 tỷ',
        href: '/nam-hoa-xuan/nha-pho?price=5to10',
        budget: '5–10 tỷ',
        description: 'Nhà 3 tầng hoàn thiện, cho thuê hoặc ở kết hợp kinh doanh.',
      },
      {
        label: 'Tài sản trên 10 tỷ',
        href: '/nam-hoa-xuan?price=over10',
        budget: 'Trên 10 tỷ',
        description: 'Lô góc, mặt tiền lớn, nhà phố kinh doanh.',
      },
    ],
    relatedPaths: ['/nam-hoa-xuan/dat-nen', '/nam-hoa-xuan/nha-pho', '/nam-hoa-xuan/gia-dat', '/hoa-xuan'],
    catalogHref: '/bat-dong-san?district=nam-hoa-xuan',
    minListingsForIndex: 0,
    uniqueContent: true,
  },
  {
    id: 'nam-hoa-xuan-dat-nen',
    path: '/nam-hoa-xuan/dat-nen',
    kind: 'cluster',
    parentPath: '/nam-hoa-xuan',
    title: 'Đất nền Nam Hòa Xuân',
    metaTitle: 'Đất nền Nam Hòa Xuân: giá theo đường & sổ hồng 2026',
    metaDescription:
      'Đất nền Nam Hòa Xuân đang bán: lọc theo đường, diện tích, hướng và ngân sách. Kèm bảng giá tham chiếu có ngày, checklist pháp lý và tin liên quan cùng khu.',
    primaryKeyword: 'đất nền nam hòa xuân',
    eyebrow: 'Nam Hòa Xuân · Đất nền',
    intro:
      'Đất nền là phân khúc chiếm tỷ trọng lớn nhất tại Nam Hòa Xuân. Bài viết này tổng hợp quỹ hàng đang bán, cách đọc giá theo loại đường và những điểm phải kiểm tra trước khi đặt cọc — dành cho cả người mua ở và nhà đầu tư trung hạn.',
    sections: [
      {
        id: 'gia-theo-duong',
        title: 'Giá đất nền đọc theo loại đường, không đọc theo diện tích',
        paragraphs: [
          'Cùng 100m² nhưng lô mặt tiền đường 7,5m và lô mặt tiền đường 23m có thể chênh 40–80%. Vì vậy khi so sánh, hãy quy đổi về giá/m² và ghi rõ loại đường, chiều ngang, hướng. Lô có chiều ngang từ 5m thường được thị trường ưa chuộng hơn lô 4m dù cùng diện tích.',
          'Các yếu tố làm tăng giá rõ nhất: gần trục Võ Chí Công, gần công viên/trường học, lô góc, hướng Đông Nam hoặc view sông. Các yếu tố làm giảm giá: đường cụt, gần cột điện lớn, ngập cục bộ, hoặc quy hoạch treo.',
        ],
      },
      {
        id: 'phap-ly-dat',
        title: 'Checklist pháp lý đất nền',
        paragraphs: [
          'Đất nền Nam Hòa Xuân chủ yếu là đất ở lâu dài đã có sổ. Tuy nhiên vẫn có lô đang chờ sổ hoặc sổ chung, cần phân biệt rõ. Với lô chờ sổ, phải xem hợp đồng mua bán với chủ đầu tư, biên lai thanh toán và tiến độ cấp sổ.',
        ],
        bullets: [
          'Sổ hồng riêng, mục đích đất ở lâu dài.',
          'Đối chiếu diện tích, chiều ngang, hướng trên sổ với thực địa.',
          'Kiểm tra thế chấp, nợ thuế, phí hạ tầng.',
          'Xác nhận quy hoạch 1/500 và chỉ giới xây dựng.',
        ],
      },
      {
        id: 'chon-lo',
        title: 'Chọn lô theo mục tiêu sử dụng',
        paragraphs: [
          'Mua để xây ở: ưu tiên lô 5m ngang trở lên, đường thông, gần tiện ích. Mua tích sản: ưu tiên lô diện tích vừa, pháp lý sạch, thanh khoản cao. Mua đầu tư ngắn hạn: chỉ nên vào khi giá/m² thấp hơn mặt bằng cùng đường ít nhất 8–10% và có lý do rõ ràng.',
        ],
      },
    ],
    highlights: ['Giá theo loại đường', 'Sổ hồng riêng', 'Lô 4–10m ngang', 'Checklist cọc an toàn'],
    faqs: [
      {
        question: 'Đất nền Nam Hòa Xuân giá bao nhiêu một mét vuông?',
        answer:
          'Mặt bằng phổ biến tháng 11/2026 khoảng 33–46 triệu/m² với đường 7,5m và cao hơn ở trục lớn. Giá thay đổi theo block, chiều ngang và hướng; cần so sánh cùng đường trước khi kết luận đắt hay rẻ.',
      },
      {
        question: 'Nên mua đất nền hay nhà phố Nam Hòa Xuân?',
        answer:
          'Nếu cần dòng tiền ngay, nhà phố cho thuê được phù hợp hơn. Nếu muốn tối ưu giá/m² đất và chủ động xây theo nhu cầu, đất nền phù hợp hơn. Cả hai đều cần pháp lý rõ và vị trí thực tế tốt.',
      },
      {
        question: 'Lô góc có đáng mua không?',
        answer:
          'Lô góc có lợi thế kinh doanh và thông thoáng, nhưng giá cao hơn 15–30%. Chỉ nên mua nếu mục tiêu sử dụng khai thác được lợi thế hai mặt tiền, hoặc giá vẫn hợp lý so với lô cùng đường.',
      },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: 'Đường 7,5m', value: '33 – 46 triệu/m²' },
        { label: 'Đường 11,5m – 15m', value: '42 – 58 triệu/m²' },
        { label: 'Đường 23m', value: '60 – 90 triệu/m²' },
      ],
      note: 'Giá tham chiếu từ tin đang bán, chưa bao gồm phí sang tên.',
    },
    map: NAM_HOA_XUAN_MAP,
    listingCriteria: { areas: ['nam-hoa-xuan'], types: ['Đất nền'], transaction: 'Bán' },
    ctas: [
      { label: 'Đất nền dưới 4 tỷ', href: '/nam-hoa-xuan/dat-nen?price=3to5', budget: 'Dưới 4 tỷ', description: 'Lô nhỏ, đường nhánh, pháp lý sạch.' },
      { label: 'Đất nền 4–8 tỷ', href: '/nam-hoa-xuan/dat-nen?price=5to10', budget: '4–8 tỷ', description: 'Đường 7,5m–15m, lô 5m ngang.' },
      { label: 'Đất nền trên 8 tỷ', href: '/nam-hoa-xuan/dat-nen?price=over10', budget: 'Trên 8 tỷ', description: 'Trục lớn, lô góc, diện tích rộng.' },
    ],
    relatedPaths: ['/nam-hoa-xuan', '/nam-hoa-xuan/nha-pho', '/nam-hoa-xuan/gia-dat', '/kien-thuc/phap-ly'],
    catalogHref: '/bat-dong-san?district=nam-hoa-xuan',
    minListingsForIndex: 3,
    uniqueContent: true,
  },
  {
    id: 'nam-hoa-xuan-nha-pho',
    path: '/nam-hoa-xuan/nha-pho',
    kind: 'cluster',
    parentPath: '/nam-hoa-xuan',
    title: 'Nhà phố Nam Hòa Xuân',
    metaTitle: 'Nhà phố Nam Hòa Xuân: giá bán & dòng tiền cho thuê 2026',
    metaDescription:
      'Nhà phố Nam Hòa Xuân đang bán: nhà 3 tầng hoàn thiện, mặt tiền kinh doanh, sổ hồng riêng. Lọc theo đường, giá và diện tích, kèm phân tích dòng tiền thuê.',
    primaryKeyword: 'nhà phố nam hòa xuân',
    eyebrow: 'Nam Hòa Xuân · Nhà phố',
    intro:
      'Nhà phố Nam Hòa Xuân hấp dẫn nhờ khả năng ở kết hợp cho thuê và kinh doanh. Trang này tổng hợp nhà phố đang bán, cách định giá phần đất – phần xây dựng và các tiêu chí chọn nhà có dòng tiền thực.',
    sections: [
      {
        id: 'dinh-gia',
        title: 'Định giá nhà phố: tách đất và xây dựng',
        paragraphs: [
          'Một căn nhà phố 100m² đất, 3 tầng, có thể được chào bán 6 tỷ. Trong đó giá đất có thể chiếm 4–4,5 tỷ, phần xây dựng 1,5–2 tỷ. Nếu không tách được hai phần này, rất dễ mua đắt phần xây dựng đã khấu hao.',
          'Cách kiểm tra nhanh: lấy giá/m² đất trung bình cùng đường nhân diện tích đất, phần còn lại là giá trị xây dựng. So sánh với chi phí xây mới 6–8 triệu/m² sàn để biết căn nhà đang được định giá hợp lý hay không.',
        ],
      },
      {
        id: 'dong-tien',
        title: 'Dòng tiền cho thuê nhà phố',
        paragraphs: [
          'Nhà phố hoàn thiện ở đường nội khu thường cho thuê nguyên căn 12–20 triệu/tháng. Nhà có mặt tiền kinh doanh tốt có thể cho thuê theo tầng hoặc theo hợp đồng dài hạn với giá cao hơn, nhưng cần cải tạo phù hợp.',
          'Tỷ suất cho thuê gộp phổ biến 3–4%/năm. Đây là mức phù hợp với mục tiêu giữ tài sản và có dòng tiền, không phải mức đầu cơ. Nên trừ thêm 1–2 tháng trống và chi phí sửa chữa mỗi năm khi tính toán thực tế.',
        ],
      },
      {
        id: 'chon-nha',
        title: 'Tiêu chí chọn nhà phố nên xem trước',
        paragraphs: [
          'Ưu tiên nhà có chiều ngang từ 5m, đường trước nhà thông và không ngập. Kiểm tra kết cấu, tuổi công trình, giấy phép xây dựng và hiện trạng hoàn công. Với nhà cũ, chi phí sửa chữa có thể vượt dự toán nếu hệ thống điện nước xuống cấp.',
        ],
        bullets: [
          'Chiều ngang ≥5m, đường thông, vỉa hè rộng.',
          'Không ngập sau mưa lớn, không gần cột điện cao thế.',
          'Giấy phép xây dựng và bản vẽ hoàn công đầy đủ.',
          'Dòng tiền thuê thực tế, không chỉ theo lời giới thiệu.',
        ],
      },
    ],
    highlights: ['Nhà 3 tầng hoàn thiện', 'Cho thuê 12–20 triệu/tháng', 'Mặt tiền kinh doanh', 'Sổ hồng riêng'],
    faqs: [
      {
        question: 'Nhà phố Nam Hòa Xuân giá bao nhiêu?',
        answer:
          'Tham chiếu tháng 11/2026: nhà phố 3 tầng khoảng 100m² đất phổ biến 4,8–7,2 tỷ tùy đường, chiều ngang và mức hoàn thiện. Nhà mặt tiền kinh doanh có thể cao hơn đáng kể.',
      },
      {
        question: 'Nhà phố Nam Hòa Xuân cho thuê được bao nhiêu?',
        answer:
          'Nguyên căn phổ biến 12–20 triệu/tháng; mặt tiền kinh doanh tốt có thể cao hơn. Tỷ suất gộp thường 3–4%/năm, cần trừ thời gian trống và chi phí sửa chữa để tính đúng dòng tiền ròng.',
      },
      {
        question: 'Có nên mua nhà phố xây sẵn hay mua đất tự xây?',
        answer:
          'Mua nhà xây sẵn có dòng tiền ngay nhưng dễ trả cao cho phần xây dựng. Mua đất tự xây chủ động hơn nhưng cần thời gian và kinh nghiệm. Cần so sánh giá đất cùng đường trước khi quyết định.',
      },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: 'Nhà 3 tầng 100m² đất', value: '4,8 – 7,2 tỷ' },
        { label: 'Nhà mặt tiền kinh doanh', value: '7,0 – 12,0 tỷ' },
        { label: 'Cho thuê nguyên căn', value: '12 – 20 triệu/tháng' },
      ],
      note: 'Giá bán tham chiếu, chưa bao gồm nội thất và phí sang tên.',
    },
    map: NAM_HOA_XUAN_MAP,
    listingCriteria: {
      areas: ['nam-hoa-xuan'],
      types: ['Nhà Phố', 'Biệt thự', 'Villa', 'Shophouse'],
      transaction: 'Bán',
    },
    ctas: [
      { label: 'Nhà phố 4–6 tỷ', href: '/nam-hoa-xuan/nha-pho?price=3to5', budget: '4–6 tỷ', description: 'Nhà 2–3 tầng, đường nội khu.' },
      { label: 'Nhà phố 6–10 tỷ', href: '/nam-hoa-xuan/nha-pho?price=5to10', budget: '6–10 tỷ', description: 'Nhà hoàn thiện, mặt tiền rộng.' },
      { label: 'Mặt tiền kinh doanh', href: '/nam-hoa-xuan/nha-pho?price=over10', budget: 'Trên 10 tỷ', description: 'Vị trí thương mại, dòng tiền cao.' },
    ],
    relatedPaths: ['/nam-hoa-xuan', '/nam-hoa-xuan/dat-nen', '/nam-hoa-xuan/gia-dat', '/kien-thuc/kinh-nghiem-mua-ban'],
    catalogHref: '/bat-dong-san?district=nam-hoa-xuan',
    minListingsForIndex: 3,
    uniqueContent: true,
  },
  {
    id: 'nam-hoa-xuan-gia-dat',
    path: '/nam-hoa-xuan/gia-dat',
    kind: 'price',
    parentPath: '/nam-hoa-xuan',
    title: 'Giá đất Nam Hòa Xuân theo đường',
    metaTitle: 'Giá đất Nam Hòa Xuân 2026: bảng giá theo đường có nguồn',
    metaDescription:
      'Bảng giá đất Nam Hòa Xuân tháng 11/2026 theo loại đường, kèm nguồn dữ liệu, cách quy đổi giá/m² và các yếu tố làm chênh giá giữa hai lô cùng diện tích.',
    primaryKeyword: 'giá đất nam hòa xuân',
    eyebrow: 'Dữ liệu giá · Có ngày & nguồn',
    intro:
      'Giá đất Nam Hòa Xuân chỉ có ý nghĩa khi gắn với loại đường, chiều ngang và hướng. Trang này công bố bảng giá tham chiếu có ngày cập nhật và nguồn thu thập, kèm cách quy đổi để so sánh hai lô khác nhau.',
    sections: [
      {
        id: 'bang-gia',
        title: 'Đọc bảng giá đúng cách',
        paragraphs: [
          'Bảng giá bên dưới là khoảng giá tin đang bán, không phải giá giao dịch chốt. Khi so sánh, luôn quy về giá/m² và ghi rõ loại đường. Hai lô cùng diện tích nhưng khác chiều ngang có thể chênh 10–20%; lô góc có thể chênh 15–30%.',
        ],
      },
      {
        id: 'yeu-to',
        title: 'Các yếu tố làm chênh giá',
        paragraphs: [
          'Vị trí gần trục lớn, công viên, trường học và hướng Đông Nam là các yếu tố tăng giá rõ nhất. Ngược lại, đường cụt, gần hạ tầng kỹ thuật, ngập cục bộ hoặc quy hoạch treo làm giảm thanh khoản và giá bán.',
          'Nên khảo sát ít nhất 3 lô cùng đường để có mặt bằng. Nếu chỉ xem một lô, rất dễ lấy giá chào bán cao nhất làm chuẩn.',
        ],
      },
      {
        id: 'cap-nhat',
        title: 'Cách House & Life cập nhật dữ liệu',
        paragraphs: [
          'Dữ liệu được tổng hợp từ tin đăng công khai trên House & Life, đối chiếu khảo sát giao dịch thực tế tại khu vực. Ngày cập nhật và nguồn được ghi ngay dưới bảng giá. Khi dữ liệu mới hơn, trang sẽ thay bảng giá và ngày cập nhật tương ứng.',
        ],
      },
    ],
    highlights: ['Có ngày cập nhật', 'Nguồn dữ liệu rõ ràng', 'Quy đổi giá/m²', 'So sánh theo loại đường'],
    faqs: [
      {
        question: 'Bảng giá này có phải giá giao dịch thực tế không?',
        answer:
          'Không. Đây là khoảng giá tham chiếu từ tin đang bán và khảo sát giao dịch. Giá chốt thực tế phụ thuộc vào từng lô, thời điểm và khả năng thương lượng.',
      },
      {
        question: 'Vì sao hai lô cùng 100m² lại chênh giá?',
        answer:
          'Khác loại đường, chiều ngang, hướng, vị trí góc và tình trạng pháp lý. Cần quy đổi về giá/m² và so sánh cùng loại đường để đánh giá đúng.',
      },
      {
        question: 'Giá đất Nam Hòa Xuân có tăng trong 12 tháng tới không?',
        answer:
          'Không thể dự báo chắc chắn. Giá phụ thuộc vào hạ tầng, nguồn cung và thanh khoản khu vực. Nhà đầu tư nên tính kịch bản thận trọng và chỉ mua khi giá/m² hợp lý so với mặt bằng cùng đường.',
      },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: 'Đường 5,5m – 7,5m', value: '33 – 46 triệu/m²' },
        { label: 'Đường 11,5m – 15m', value: '42 – 58 triệu/m²' },
        { label: 'Đường 23m – 33m', value: '60 – 90 triệu/m²' },
        { label: 'Lô góc', value: '+15–30%' },
      ],
      note: 'Giá tham chiếu, chưa bao gồm phí sang tên và phí hạ tầng.',
    },
    map: NAM_HOA_XUAN_MAP,
    listingCriteria: { areas: ['nam-hoa-xuan'], types: ['Đất nền'], transaction: 'Bán' },
    ctas: [
      { label: 'Xem đất nền đang bán', href: '/nam-hoa-xuan/dat-nen', budget: 'Mọi ngân sách', description: 'Quỹ hàng cập nhật theo đường và diện tích.' },
      { label: 'Tính giá/m²', href: '/tien-ich/gia-m2', budget: 'Công cụ', description: 'Quy đổi nhanh giá ra mỗi mét vuông.' },
    ],
    relatedPaths: ['/nam-hoa-xuan', '/nam-hoa-xuan/dat-nen', '/nam-hoa-xuan/nha-pho', '/tien-ich/gia-m2'],
    catalogHref: '/bat-dong-san?district=nam-hoa-xuan',
    minListingsForIndex: 0,
    uniqueContent: true,
  },
  {
    id: 'hoa-xuan',
    path: '/hoa-xuan',
    kind: 'area',
    title: 'Bất động sản Hòa Xuân',
    metaTitle: 'BĐS Hòa Xuân Đà Nẵng: nhà phố, đất nền & giá 2026',
    metaDescription:
      'Bất động sản Hòa Xuân Đà Nẵng: nhà phố, đất nền, mặt bằng kinh doanh. Tổng quan hạ tầng, giá tham chiếu có ngày và tin liên quan theo khu vực.',
    primaryKeyword: 'bất động sản hòa xuân',
    eyebrow: 'Khu vực · Hòa Xuân',
    intro:
      'Hòa Xuân là khu đô thị phía nam Đà Nẵng gồm nhiều phân khu, kết nối trung tâm qua các cầu Nguyễn Tri Phương và Cẩm Lệ. Đây là vùng có nguồn nhà phố, đất nền và mặt bằng kinh doanh đa dạng, phù hợp cả ở thực và đầu tư trung hạn.',
    sections: [
      {
        id: 'tong-quan',
        title: 'Tổng quan khu vực',
        paragraphs: [
          'Hòa Xuân tiếp giáp Cẩm Lệ, Hải Châu và khu vực phía tây Quảng Nam. Hạ tầng giao thông tương đối hoàn chỉnh, nhiều trường học và chợ dân sinh. Khu vực có cả nhà phố xây sẵn và đất nền, phù hợp nhiều mức ngân sách.',
        ],
      },
      {
        id: 'so-sanh',
        title: 'Hòa Xuân và Nam Hòa Xuân',
        paragraphs: [
          'Nam Hòa Xuân là phần phía nam giáp sông Cẩm Lệ, thường có giá cao hơn nhờ vị trí và trục lớn. Khu vực còn lại của Hòa Xuân đa dạng hơn về giá, phù hợp người mua ở thực với ngân sách thấp hơn.',
        ],
      },
      {
        id: 'chon-mua',
        title: 'Nên chọn sản phẩm nào',
        paragraphs: [
          'Nếu ưu tiên thanh khoản và mặt bằng giá rõ ràng, tập trung Nam Hòa Xuân. Nếu ngân sách hạn chế hoặc cần diện tích lớn, mở rộng sang các phân khu còn lại của Hòa Xuân và kiểm tra kỹ quy hoạch từng block.',
        ],
      },
    ],
    highlights: ['Kết nối trung tâm qua 2 cầu', 'Nhiều trường học, chợ', 'Nhà phố & đất nền', 'Nhiều mức ngân sách'],
    faqs: [
      { question: 'Hòa Xuân có phải Nam Hòa Xuân không?', answer: 'Không. Nam Hòa Xuân là một phần phía nam của khu đô thị Hòa Xuân, giáp sông Cẩm Lệ và các trục lớn.' },
      { question: 'Giá BĐS Hòa Xuân bao nhiêu?', answer: 'Tùy phân khu và loại hình. Đất nền phổ biến 30–50 triệu/m²; nhà phố hoàn thiện thường 4,5–8 tỷ. Cần so sánh cùng đường.' },
      { question: 'Hòa Xuân có ngập không?', answer: 'Một số vị trí trũng có thể ngập cục bộ sau mưa lớn. Nên khảo sát thực địa và hỏi dân cư tại block trước khi mua.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: 'Đất nền', value: '30 – 50 triệu/m²' },
        { label: 'Nhà phố 3 tầng', value: '4,5 – 8,0 tỷ' },
      ],
      note: 'Giá tham chiếu toàn khu Hòa Xuân, chênh lệch theo phân khu.',
    },
    map: { lat: 15.9975, lng: 108.216, zoom: 13, label: 'Hòa Xuân, Cẩm Lệ, Đà Nẵng' },
    listingCriteria: { areas: ['hoa-xuan', 'nam-hoa-xuan'], transaction: 'Bán' },
    ctas: [
      { label: 'Xem nhà đất Hòa Xuân', href: '/bat-dong-san?district=hoa-xuan', budget: 'Mọi ngân sách', description: 'Danh sách đang bán trong khu vực.' },
      { label: 'Chuyên sâu Nam Hòa Xuân', href: '/nam-hoa-xuan', budget: 'Pillar', description: 'Phân tích và quỹ hàng nhà đất lẻ.' },
    ],
    relatedPaths: ['/nam-hoa-xuan', '/khu-vuc/da-nang/hoa-xuan', '/can-ho-hoa-xuan', '/ngu-hanh-son'],
    catalogHref: '/bat-dong-san?district=hoa-xuan',
    minListingsForIndex: 3,
    uniqueContent: true,
  },
  {
    id: 'ngu-hanh-son',
    path: '/ngu-hanh-son',
    kind: 'area',
    title: 'Bất động sản Ngũ Hành Sơn',
    metaTitle: 'BĐS Ngũ Hành Sơn: đất nền, nhà phố ven biển 2026',
    metaDescription:
      'Bất động sản Ngũ Hành Sơn Đà Nẵng: đất nền, nhà phố, khu ven biển và Mai Đăng Chơn. Giá tham chiếu có ngày, pháp lý và tin đang bán theo khu vực.',
    primaryKeyword: 'bất động sản ngũ hành sơn',
    eyebrow: 'Khu vực · Ngũ Hành Sơn',
    intro:
      'Ngũ Hành Sơn là cửa ngõ phía đông nam Đà Nẵng, nơi hội tụ đất nền ven biển, nhà phố và các khu dân cư mới như Mai Đăng Chơn, Bá Tùng. Khu vực này phù hợp cả mua ở, kinh doanh du lịch và tích sản dài hạn.',
    sections: [
      {
        id: 'vi-tri',
        title: 'Vị trí và hạ tầng',
        paragraphs: [
          'Ngũ Hành Sơn kết nối trung tâm qua các trục Ngũ Hành Sơn, Lê Văn Hiến và Võ Chí Công. Bãi biển Mỹ Khê – Sơn Trà ở phía bắc, khu danh thắng Ngũ Hành Sơn ở trung tâm. Đây là khu vực có nhiều dự án du lịch và dịch vụ.',
        ],
      },
      {
        id: 'phan-khuc',
        title: 'Các phân khúc đáng chú ý',
        paragraphs: [
          'Đất nền Mai Đăng Chơn và Bá Tùng phù hợp xây ở hoặc đầu tư trung hạn. Nhà phố ven biển phù hợp kinh doanh lưu trú. Với sản phẩm gần biển, cần kiểm tra quy hoạch và mục đích sử dụng đất kỹ hơn.',
        ],
      },
      {
        id: 'luu-y',
        title: 'Lưu ý khi mua',
        paragraphs: [
          'Giá ven biển biến động mạnh theo mùa du lịch và dòng khách. Nên tính toán dòng tiền thận trọng, trừ thời gian trống và chi phí vận hành. Với đất nền, ưu tiên sổ hồng riêng và đường thông.',
        ],
      },
    ],
    highlights: ['Ven biển Mỹ Khê', 'Mai Đăng Chơn, Bá Tùng', 'Đất nền & nhà phố', 'Tiềm năng du lịch'],
    faqs: [
      { question: 'Ngũ Hành Sơn có những khu nào đáng mua?', answer: 'Mai Đăng Chơn, Bá Tùng, khu ven biển Mỹ Khê và các trục Lê Văn Hiến – Ngũ Hành Sơn. Mỗi khu có mức giá và mục tiêu sử dụng khác nhau.' },
      { question: 'Đất nền Mai Đăng Chơn giá bao nhiêu?', answer: 'Tham chiếu phổ biến 25–45 triệu/m² tùy vị trí và loại đường. Cần kiểm tra quy hoạch và pháp lý từng lô.' },
      { question: 'Mua BĐS ven biển Ngũ Hành Sơn để cho thuê có hiệu quả không?', answer: 'Có thể, nhưng phụ thuộc vị trí, mô hình vận hành và mùa du lịch. Nên tính dòng tiền ròng sau chi phí và thời gian trống.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: 'Đất nền Mai Đăng Chơn', value: '25 – 45 triệu/m²' },
        { label: 'Nhà phố ven biển', value: '6,0 – 15,0 tỷ' },
      ],
      note: 'Giá tham chiếu, chênh lệch lớn theo khoảng cách tới biển.',
    },
    map: { lat: 16.003, lng: 108.263, zoom: 13, label: 'Ngũ Hành Sơn, Đà Nẵng' },
    listingCriteria: { areas: ['ngu-hanh-son'], transaction: 'Bán' },
    ctas: [
      { label: 'Xem BĐS Ngũ Hành Sơn', href: '/bat-dong-san?district=ngu-hanh-son', budget: 'Mọi ngân sách', description: 'Đất nền, nhà phố và sản phẩm ven biển.' },
      { label: 'Tính lợi suất cho thuê', href: '/tien-ich/loi-suat-cho-thue', budget: 'Công cụ', description: 'Ước tính dòng tiền trước khi mua.' },
    ],
    relatedPaths: ['/hoa-xuan', '/fpt-city-va-lang-dai-hoc', '/khu-vuc/da-nang/ngu-hanh-son', '/tien-ich/loi-suat-cho-thue'],
    catalogHref: '/bat-dong-san?district=ngu-hanh-son',
    minListingsForIndex: 3,
    uniqueContent: true,
  },
  {
    id: 'fpt-city-va-lang-dai-hoc',
    path: '/fpt-city-va-lang-dai-hoc',
    kind: 'area',
    title: 'FPT City & Làng Đại học',
    metaTitle: 'BĐS FPT City & Làng Đại học Đà Nẵng 2026',
    metaDescription:
      'Bất động sản FPT City và Làng Đại học Đà Nẵng: đất nền, nhà phố, căn hộ cho thuê sinh viên. Giá tham chiếu có ngày, pháp lý và tin đang bán.',
    primaryKeyword: 'bất động sản fpt city',
    eyebrow: 'Khu vực · FPT City',
    intro:
      'FPT City và khu Làng Đại học phía tây Đà Nẵng là thị trường gắn với nhu cầu ở và cho thuê của sinh viên, giảng viên và nhân viên công nghệ. Nguồn hàng chủ yếu là đất nền, nhà phố và căn hộ dịch vụ.',
    sections: [
      {
        id: 'nhu-cau',
        title: 'Nhu cầu thuê và ở thực',
        paragraphs: [
          'Sự hiện diện của Đại học Đà Nẵng, FPT và các khu công nghệ tạo nhu cầu thuê ổn định quanh năm. Căn hộ dịch vụ và nhà phố cho thuê theo phòng có thể đạt tỷ suất tốt nếu vị trí gần trường và giá đầu tư hợp lý.',
        ],
      },
      {
        id: 'dat-nen',
        title: 'Đất nền và nhà phố',
        paragraphs: [
          'Đất nền FPT City có pháp lý đa dạng, cần kiểm tra mục đích sử dụng và thời hạn sở hữu. Nhà phố xây sẵn phù hợp cho thuê nguyên căn hoặc theo phòng. Nên ưu tiên đường thông và gần trục chính.',
        ],
      },
      {
        id: 'rui-ro',
        title: 'Rủi ro cần tránh',
        paragraphs: [
          'Tránh mua đất nông nghiệp chờ chuyển đổi nếu không có thông tin quy hoạch rõ. Tránh trả giá cao cho phần xây dựng đã xuống cấp. Với sản phẩm cho thuê, cần tính thời gian trống theo mùa tuyển sinh.',
        ],
      },
    ],
    highlights: ['Gần ĐH Đà Nẵng & FPT', 'Nhu cầu thuê sinh viên', 'Đất nền & nhà phố', 'Căn hộ dịch vụ'],
    faqs: [
      { question: 'FPT City có phải khu đô thị riêng không?', answer: 'FPT City là khu đô thị phía tây Đà Nẵng, gần các trường đại học và khu công nghệ. Khu vực có nhiều dự án và loại hình đất khác nhau.' },
      { question: 'Mua đất FPT City cần lưu ý gì?', answer: 'Kiểm tra mục đích sử dụng, thời hạn sở hữu và quy hoạch 1/500. Một số lô có pháp lý phức tạp hơn đất ở lâu dài thông thường.' },
      { question: 'Cho thuê phòng trọ khu Làng Đại học có lãi không?', answer: 'Có thể, nếu giá đầu tư hợp lý và vị trí gần trường. Cần tính chi phí vận hành, thời gian trống và quy định phòng cháy chữa cháy.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: 'Đất nền FPT City', value: '18 – 35 triệu/m²' },
        { label: 'Nhà phố cho thuê', value: '3,0 – 7,0 tỷ' },
      ],
      note: 'Giá tham chiếu, phụ thuộc mục đích sử dụng và vị trí.',
    },
    map: { lat: 15.967, lng: 108.247, zoom: 13, label: 'FPT City, Ngũ Hành Sơn, Đà Nẵng' },
    listingCriteria: { areas: ['fpt-city'], transaction: 'Bán' },
    ctas: [
      { label: 'Xem BĐS FPT City', href: '/bat-dong-san?district=fpt-city', budget: 'Mọi ngân sách', description: 'Đất nền, nhà phố và căn hộ.' },
      { label: 'Tính khả năng vay', href: '/tien-ich/kha-nang-vay', budget: 'Công cụ', description: 'Ước tính khoản vay theo thu nhập.' },
    ],
    relatedPaths: ['/ngu-hanh-son', '/hoa-xuan', '/tien-ich/loi-suat-cho-thue', '/kien-thuc/ha-tang'],
    catalogHref: '/bat-dong-san?district=fpt-city',
    minListingsForIndex: 3,
    uniqueContent: true,
  },
  {
    id: 'can-ho-hoa-xuan',
    path: '/can-ho-hoa-xuan',
    kind: 'area',
    title: 'Căn hộ Hòa Xuân & ven sông Hàn',
    metaTitle: 'Căn hộ Hòa Xuân: Spana, S-Light, Cora, FourS 2026',
    metaDescription:
      'Căn hộ Hòa Xuân và ven sông Hàn: Spana, S-Light, Cora, FourS, Sun Symphony. Giá tham chiếu, dòng tiền cho thuê và tin đang bán theo dự án.',
    primaryKeyword: 'căn hộ hòa xuân',
    eyebrow: 'Khu vực · Căn hộ',
    intro:
      'Cụm căn hộ Hòa Xuân – ven sông Hàn tập trung các tòa Spana, S-Light, Cora, FourS và Sun Symphony. Đây là khu vực có nguồn căn hộ mới, tiện ích đồng bộ và nhu cầu thuê ổn định từ nhân viên, chuyên gia và khách lưu trú dài ngày.',
    sections: [
      {
        id: 'du-an',
        title: 'Các tòa cần biết',
        paragraphs: [
          'Spana, S-Light, Cora và FourS là các tòa trong hệ sinh thái Sun Symphony ven sông Hàn. Mỗi tòa có thế mạnh riêng về view, tiện ích và loại căn. Giá thứ cấp chênh nhau theo tầng, hướng và tình trạng nội thất.',
        ],
      },
      {
        id: 'dong-tien',
        title: 'Dòng tiền cho thuê căn hộ',
        paragraphs: [
          'Căn hộ 1–2 phòng ngủ tại khu vực này cho thuê phổ biến 8–18 triệu/tháng tùy dự án và nội thất. Tỷ suất gộp 3–5%/năm. Cần trừ phí quản lý, thời gian trống và chi phí nội thất để tính đúng lợi suất ròng.',
        ],
      },
      {
        id: 'chon-can',
        title: 'Chọn căn theo mục tiêu',
        paragraphs: [
          'Mua ở: ưu tiên hướng view, tiện ích và pháp lý. Mua cho thuê: ưu tiên diện tích vừa, nội thất cơ bản và vị trí gần nhu cầu thuê. Mua tích sản: ưu tiên dự án có ban quản lý tốt và thanh khoản thứ cấp.',
        ],
      },
    ],
    highlights: ['Spana · S-Light · Cora · FourS', 'Ven sông Hàn', 'Cho thuê 8–18 triệu/tháng', 'Tiện ích đồng bộ'],
    faqs: [
      { question: 'Căn hộ Hòa Xuân gồm những dự án nào?', answer: 'Chủ yếu là Spana, S-Light, Cora, FourS và Sun Symphony ven sông Hàn. Mỗi tòa có mức giá và loại căn khác nhau.' },
      { question: 'Căn hộ 2 phòng ngủ cho thuê được bao nhiêu?', answer: 'Phổ biến 10–18 triệu/tháng tùy dự án, tầng, view và nội thất. Cần trừ phí quản lý và thời gian trống khi tính lợi suất.' },
      { question: 'Nên mua căn hộ nào để cho thuê?', answer: 'Ưu tiên căn diện tích vừa, nội thất cơ bản, gần nhu cầu thuê và có ban quản lý tốt. So sánh giá/m² và lợi suất ròng giữa các tòa trước khi chọn.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: 'Căn 1 phòng ngủ', value: '1,8 – 3,2 tỷ' },
        { label: 'Căn 2 phòng ngủ', value: '2,8 – 5,0 tỷ' },
        { label: 'Cho thuê 1–2PN', value: '8 – 18 triệu/tháng' },
      ],
      note: 'Giá thứ cấp tham chiếu, chưa gồm nội thất và phí quản lý.',
    },
    map: { lat: 16.043, lng: 108.226, zoom: 14, label: 'Ven sông Hàn, Đà Nẵng' },
    listingCriteria: {
      types: ['Căn Hộ'],
      areas: ['nam-hoa-xuan', 'hoa-xuan'],
      transaction: 'Bán',
    },
    ctas: [
      { label: 'Căn hộ dưới 3 tỷ', href: '/can-ho-hoa-xuan?price=under3', budget: 'Dưới 3 tỷ', description: 'Căn 1 phòng ngủ, phù hợp cho thuê.' },
      { label: 'Căn hộ 3–5 tỷ', href: '/can-ho-hoa-xuan?price=3to5', budget: '3–5 tỷ', description: 'Căn 2 phòng ngủ, tiện ích đầy đủ.' },
      { label: 'So sánh dự án', href: '/can-ho-hoa-xuan/so-sanh', budget: 'Phân tích', description: 'So sánh Spana, S-Light, Cora, FourS.' },
    ],
    relatedPaths: ['/can-ho-hoa-xuan/spana', '/can-ho-hoa-xuan/s-light', '/can-ho-hoa-xuan/cora', '/can-ho-hoa-xuan/fours', '/can-ho-hoa-xuan/so-sanh'],
    catalogHref: '/can-ho-cao-cap-da-nang',
    minListingsForIndex: 3,
    uniqueContent: true,
  },
  {
    id: 'can-ho-spana',
    path: '/can-ho-hoa-xuan/spana',
    kind: 'project',
    parentPath: '/can-ho-hoa-xuan',
    title: 'Căn hộ Spana',
    metaTitle: 'Căn hộ Spana Đà Nẵng: giá bán & cho thuê 2026',
    metaDescription:
      'Căn hộ Spana ven sông Hàn: giá thứ cấp, loại căn, dòng tiền cho thuê và tin đang bán. Kèm checklist pháp lý và so sánh với S-Light, Cora, FourS.',
    primaryKeyword: 'căn hộ spana',
    eyebrow: 'Dự án · Sun Symphony',
    intro:
      'Spana là một trong các tòa căn hộ thuộc hệ sinh thái Sun Symphony ven sông Hàn. Sản phẩm phù hợp nhu cầu ở và cho thuê nhờ vị trí gần trung tâm, tiện ích nội khu và nguồn khách thuê ổn định.',
    sections: [
      {
        id: 'tong-quan',
        title: 'Tổng quan Spana',
        paragraphs: [
          'Spana có nhiều loại căn từ 1 đến 3 phòng ngủ, tầng cao view sông hoặc view thành phố. Giá thứ cấp chênh theo tầng, hướng và tình trạng nội thất. Cần kiểm tra phí quản lý và tiện ích thực tế trước khi mua.',
        ],
      },
      {
        id: 'dau-tu',
        title: 'Góc nhìn đầu tư',
        paragraphs: [
          'Căn 1–2 phòng ngủ dễ cho thuê hơn căn lớn. Tỷ suất gộp phổ biến 3–5%/năm. Nên so sánh giá/m² với S-Light, Cora và FourS để chọn căn có dư địa tốt hơn.',
        ],
      },
    ],
    highlights: ['Ven sông Hàn', 'Căn 1–3 phòng ngủ', 'Cho thuê ổn định', 'Thuộc Sun Symphony'],
    faqs: [
      { question: 'Căn hộ Spana giá bao nhiêu?', answer: 'Tham chiếu 1,8–5,0 tỷ tùy số phòng ngủ, tầng và nội thất. Cần kiểm tra giá thứ cấp thực tế từng căn.' },
      { question: 'Spana có phù hợp để cho thuê không?', answer: 'Có, đặc biệt căn 1–2 phòng ngủ. Tỷ suất gộp 3–5%/năm, cần trừ phí quản lý và thời gian trống.' },
      { question: 'Mua Spana cần kiểm tra gì?', answer: 'Sổ hồng, phí quản lý, tình trạng nội thất, hướng và view thực tế. Nên xem căn trực tiếp thay vì chỉ qua ảnh.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: '1 phòng ngủ', value: '1,8 – 3,0 tỷ' },
        { label: '2 phòng ngủ', value: '2,8 – 4,5 tỷ' },
      ],
      note: 'Giá thứ cấp tham chiếu.',
    },
    map: { lat: 16.043, lng: 108.226, zoom: 14, label: 'Spana, ven sông Hàn, Đà Nẵng' },
    listingCriteria: { types: ['Căn Hộ'], projectAny: ['Spana'], transaction: 'Bán' },
    ctas: [
      { label: 'Căn Spana đang bán', href: '/can-ho-hoa-xuan?project=Sun%20Spana', budget: 'Theo dự án', description: 'Danh sách căn Spana hiện có.' },
      { label: 'So sánh 4 tòa', href: '/can-ho-hoa-xuan/so-sanh', budget: 'Phân tích', description: 'Spana, S-Light, Cora, FourS.' },
    ],
    relatedPaths: ['/can-ho-hoa-xuan', '/can-ho-hoa-xuan/s-light', '/can-ho-hoa-xuan/cora', '/can-ho-hoa-xuan/fours', '/can-ho-hoa-xuan/so-sanh'],
    catalogHref: '/bat-dong-san?project=Sun%20Spana',
    minListingsForIndex: 0,
    uniqueContent: true,
  },
  {
    id: 'can-ho-s-light',
    path: '/can-ho-hoa-xuan/s-light',
    kind: 'project',
    parentPath: '/can-ho-hoa-xuan',
    title: 'Căn hộ S-Light',
    metaTitle: 'Căn hộ S-Light Đà Nẵng: giá bán & dòng tiền 2026',
    metaDescription:
      'Căn hộ S-Light ven sông Hàn: giá bán, loại căn, cho thuê và tin đang bán. So sánh với Spana, Cora, FourS trước khi chọn.',
    primaryKeyword: 'căn hộ s-light',
    eyebrow: 'Dự án · Sun Symphony',
    intro:
      'S-Light là tòa căn hộ trong cụm Sun Symphony, được nhiều khách chọn nhờ vị trí ven sông và tiện ích nội khu. Bài viết tổng hợp giá tham chiếu, dòng tiền thuê và các điểm cần kiểm tra.',
    sections: [
      {
        id: 'tong-quan',
        title: 'Tổng quan S-Light',
        paragraphs: [
          'S-Light có các loại căn 1–3 phòng ngủ. Căn view sông và tầng cao thường có giá cao hơn. Cần kiểm tra hướng, view thực tế và tình trạng nội thất trước khi quyết định.',
        ],
      },
      {
        id: 'dau-tu',
        title: 'Đầu tư và cho thuê',
        paragraphs: [
          'Căn 1–2 phòng ngủ dễ khai thác cho thuê. Tỷ suất gộp 3–5%/năm. Nên so sánh giá/m² với các tòa cùng cụm để tránh mua cao.',
        ],
      },
    ],
    highlights: ['Ven sông Hàn', 'Căn 1–3 phòng ngủ', 'Tiện ích nội khu', 'Thuộc Sun Symphony'],
    faqs: [
      { question: 'S-Light khác Spana ở điểm nào?', answer: 'Cả hai thuộc Sun Symphony nhưng khác vị trí, view và loại căn. Nên so sánh giá/m², hướng và tiện ích thực tế.' },
      { question: 'Căn S-Light cho thuê được bao nhiêu?', answer: 'Phổ biến 8–18 triệu/tháng tùy số phòng ngủ và nội thất.' },
      { question: 'Có nên mua S-Light để ở không?', answer: 'Có thể, nếu vị trí và tiện ích phù hợp nhu cầu. Cần kiểm tra phí quản lý và chất lượng vận hành tòa nhà.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: '1 phòng ngủ', value: '1,9 – 3,2 tỷ' },
        { label: '2 phòng ngủ', value: '3,0 – 5,0 tỷ' },
      ],
      note: 'Giá thứ cấp tham chiếu.',
    },
    map: { lat: 16.043, lng: 108.226, zoom: 14, label: 'S-Light, ven sông Hàn, Đà Nẵng' },
    listingCriteria: { types: ['Căn Hộ'], projectAny: ['S Light', 'S-Light'], transaction: 'Bán' },
    ctas: [
      { label: 'Căn S-Light đang bán', href: '/can-ho-hoa-xuan?project=S%20Light%20Tower', budget: 'Theo dự án', description: 'Danh sách căn S-Light hiện có.' },
      { label: 'So sánh 4 tòa', href: '/can-ho-hoa-xuan/so-sanh', budget: 'Phân tích', description: 'Spana, S-Light, Cora, FourS.' },
    ],
    relatedPaths: ['/can-ho-hoa-xuan', '/can-ho-hoa-xuan/spana', '/can-ho-hoa-xuan/cora', '/can-ho-hoa-xuan/fours', '/can-ho-hoa-xuan/so-sanh'],
    catalogHref: '/bat-dong-san?project=S%20Light%20Tower',
    minListingsForIndex: 0,
    uniqueContent: true,
  },
  {
    id: 'can-ho-cora',
    path: '/can-ho-hoa-xuan/cora',
    kind: 'project',
    parentPath: '/can-ho-hoa-xuan',
    title: 'Căn hộ Cora',
    metaTitle: 'Căn hộ Cora Đà Nẵng: giá bán & cho thuê 2026',
    metaDescription:
      'Căn hộ Cora ven sông Hàn: giá thứ cấp, loại căn, dòng tiền thuê và tin đang bán. So sánh với Spana, S-Light, FourS.',
    primaryKeyword: 'căn hộ cora',
    eyebrow: 'Dự án · Sun Symphony',
    intro:
      'Cora là một tòa căn hộ trong cụm Sun Symphony, phù hợp nhu cầu ở và cho thuê. Giá thứ cấp phụ thuộc tầng, hướng và mức hoàn thiện nội thất.',
    sections: [
      {
        id: 'tong-quan',
        title: 'Tổng quan Cora',
        paragraphs: [
          'Cora có nhiều loại căn 1–3 phòng ngủ. Căn view sông và tầng cao có giá cao hơn. Cần kiểm tra hướng, view và chất lượng vận hành tòa nhà.',
        ],
      },
      {
        id: 'dau-tu',
        title: 'Góc nhìn đầu tư',
        paragraphs: [
          'Căn 1–2 phòng ngủ dễ cho thuê. Tỷ suất gộp 3–5%/năm. So sánh giá/m² với các tòa cùng cụm để chọn căn hợp lý.',
        ],
      },
    ],
    highlights: ['Ven sông Hàn', 'Căn 1–3 phòng ngủ', 'Cho thuê ổn định', 'Thuộc Sun Symphony'],
    faqs: [
      { question: 'Căn Cora giá bao nhiêu?', answer: 'Tham chiếu 1,8–4,8 tỷ tùy số phòng ngủ và tầng.' },
      { question: 'Cora có phù hợp cho thuê?', answer: 'Có, đặc biệt căn 1–2 phòng ngủ. Tỷ suất gộp 3–5%/năm.' },
      { question: 'Mua Cora cần lưu ý gì?', answer: 'Kiểm tra sổ hồng, phí quản lý, hướng và tình trạng nội thất.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: '1 phòng ngủ', value: '1,8 – 3,0 tỷ' },
        { label: '2 phòng ngủ', value: '2,8 – 4,8 tỷ' },
      ],
      note: 'Giá thứ cấp tham chiếu.',
    },
    map: { lat: 16.043, lng: 108.226, zoom: 14, label: 'Cora, ven sông Hàn, Đà Nẵng' },
    listingCriteria: { types: ['Căn Hộ'], projectAny: ['Cora'], transaction: 'Bán' },
    ctas: [
      { label: 'Căn Cora đang bán', href: '/can-ho-hoa-xuan?project=Sun%20Cora', budget: 'Theo dự án', description: 'Danh sách căn Cora hiện có.' },
      { label: 'So sánh 4 tòa', href: '/can-ho-hoa-xuan/so-sanh', budget: 'Phân tích', description: 'Spana, S-Light, Cora, FourS.' },
    ],
    relatedPaths: ['/can-ho-hoa-xuan', '/can-ho-hoa-xuan/spana', '/can-ho-hoa-xuan/s-light', '/can-ho-hoa-xuan/fours', '/can-ho-hoa-xuan/so-sanh'],
    catalogHref: '/bat-dong-san?project=Sun%20Cora',
    minListingsForIndex: 0,
    uniqueContent: true,
  },
  {
    id: 'can-ho-fours',
    path: '/can-ho-hoa-xuan/fours',
    kind: 'project',
    parentPath: '/can-ho-hoa-xuan',
    title: 'Căn hộ FourS',
    metaTitle: 'Căn hộ FourS Đà Nẵng: giá bán & cho thuê 2026',
    metaDescription:
      'Căn hộ FourS ven sông Hàn: giá thứ cấp, loại căn, dòng tiền thuê và tin đang bán. So sánh với Spana, S-Light, Cora.',
    primaryKeyword: 'căn hộ fours',
    eyebrow: 'Dự án · Sun Symphony',
    intro:
      'FourS là một trong các tòa căn hộ thuộc Sun Symphony. Sản phẩm phù hợp ở và cho thuê nhờ vị trí ven sông, tiện ích và nguồn khách thuê đa dạng.',
    sections: [
      {
        id: 'tong-quan',
        title: 'Tổng quan FourS',
        paragraphs: [
          'FourS có các loại căn 1–3 phòng ngủ. Giá phụ thuộc tầng, hướng và nội thất. Cần kiểm tra phí quản lý và tiện ích thực tế trước khi mua.',
        ],
      },
      {
        id: 'dau-tu',
        title: 'Góc nhìn đầu tư',
        paragraphs: [
          'Căn 1–2 phòng ngủ dễ cho thuê. Tỷ suất gộp 3–5%/năm. So sánh giá/m² với Spana, S-Light và Cora để chọn căn hợp lý.',
        ],
      },
    ],
    highlights: ['Ven sông Hàn', 'Căn 1–3 phòng ngủ', 'Tiện ích nội khu', 'Thuộc Sun Symphony'],
    faqs: [
      { question: 'Căn FourS giá bao nhiêu?', answer: 'Tham chiếu 1,9–5,0 tỷ tùy số phòng ngủ và tầng.' },
      { question: 'FourS có phù hợp cho thuê?', answer: 'Có, đặc biệt căn 1–2 phòng ngủ. Tỷ suất gộp 3–5%/năm.' },
      { question: 'Mua FourS cần kiểm tra gì?', answer: 'Sổ hồng, phí quản lý, hướng, view và tình trạng nội thất.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: '1 phòng ngủ', value: '1,9 – 3,2 tỷ' },
        { label: '2 phòng ngủ', value: '3,0 – 5,0 tỷ' },
      ],
      note: 'Giá thứ cấp tham chiếu.',
    },
    map: { lat: 16.043, lng: 108.226, zoom: 14, label: 'FourS, ven sông Hàn, Đà Nẵng' },
    listingCriteria: { types: ['Căn Hộ'], projectAny: ['FourS', 'Four Tower'], transaction: 'Bán' },
    ctas: [
      { label: 'Căn FourS đang bán', href: '/can-ho-hoa-xuan?project=Sun%20FourS', budget: 'Theo dự án', description: 'Danh sách căn FourS hiện có.' },
      { label: 'So sánh 4 tòa', href: '/can-ho-hoa-xuan/so-sanh', budget: 'Phân tích', description: 'Spana, S-Light, Cora, FourS.' },
    ],
    relatedPaths: ['/can-ho-hoa-xuan', '/can-ho-hoa-xuan/spana', '/can-ho-hoa-xuan/s-light', '/can-ho-hoa-xuan/cora', '/can-ho-hoa-xuan/so-sanh'],
    catalogHref: '/bat-dong-san?project=Sun%20FourS',
    minListingsForIndex: 0,
    uniqueContent: true,
  },
  {
    id: 'can-ho-hoa-xuan-so-sanh',
    path: '/can-ho-hoa-xuan/so-sanh',
    kind: 'comparison',
    parentPath: '/can-ho-hoa-xuan',
    title: 'So sánh căn hộ Spana, S-Light, Cora, FourS',
    metaTitle: 'So sánh Spana, S-Light, Cora, FourS: chọn căn nào?',
    metaDescription:
      'So sánh 4 tòa căn hộ Spana, S-Light, Cora, FourS: giá, diện tích, view, tiện ích và dòng tiền cho thuê để chọn theo mục tiêu ở hoặc đầu tư.',
    primaryKeyword: 'so sánh căn hộ spana s-light cora fours',
    eyebrow: 'So sánh dự án',
    intro:
      'Bốn tòa Spana, S-Light, Cora và FourS cùng thuộc cụm Sun Symphony ven sông Hàn nhưng khác nhau về vị trí, view, loại căn và mức giá. Trang này so sánh theo các tiêu chí quan trọng nhất khi chọn mua.',
    sections: [
      {
        id: 'tieu-chi',
        title: 'Bốn tiêu chí nên so sánh',
        paragraphs: [
          'Giá/m², hướng/view, tiện ích và dòng tiền cho thuê là bốn tiêu chí quyết định. Không nên chỉ so sánh tổng giá vì diện tích và nội thất khác nhau.',
        ],
        bullets: [
          'Giá/m² theo từng loại căn.',
          'Hướng và view thực tế.',
          'Tiện ích và phí quản lý.',
          'Khả năng cho thuê và thời gian trống.',
        ],
      },
      {
        id: 'chon-theo-muc-tieu',
        title: 'Chọn theo mục tiêu',
        paragraphs: [
          'Mua ở: ưu tiên view, hướng và tiện ích phù hợp sinh hoạt. Mua cho thuê: ưu tiên căn 1–2 phòng ngủ, nội thất cơ bản và vị trí dễ cho thuê. Mua tích sản: ưu tiên dự án có vận hành tốt và thanh khoản thứ cấp.',
        ],
      },
    ],
    highlights: ['Giá/m²', 'Hướng & view', 'Dòng tiền thuê', 'Phí quản lý'],
    faqs: [
      { question: 'Tòa nào đáng mua nhất?', answer: 'Không có câu trả lời chung. Tùy mục tiêu ở hay đầu tư, ngân sách và khẩu vị rủi ro. Nên so sánh giá/m² và dòng tiền ròng từng căn.' },
      { question: 'Nên mua căn 1 hay 2 phòng ngủ để cho thuê?', answer: 'Căn 1 phòng ngủ vốn thấp, dễ cho thuê; căn 2 phòng ngủ dòng tiền cao hơn nhưng thời gian trống có thể lâu hơn. Cần tính theo khu vực cụ thể.' },
      { question: 'Có nên mua căn view sông?', answer: 'View sông có giá cao hơn nhưng thanh khoản tốt ở phân khúc cao cấp. Chỉ nên trả premium nếu view thực sự đẹp và không bị che chắn trong tương lai.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: PRICE_SOURCE,
      stats: [
        { label: 'Spana 1PN', value: '1,8 – 3,0 tỷ' },
        { label: 'S-Light 1PN', value: '1,9 – 3,2 tỷ' },
        { label: 'Cora 1PN', value: '1,8 – 3,0 tỷ' },
        { label: 'FourS 1PN', value: '1,9 – 3,2 tỷ' },
      ],
      note: 'Giá tham chiếu, cần kiểm tra từng căn thực tế.',
    },
    map: { lat: 16.043, lng: 108.226, zoom: 14, label: 'Cụm Sun Symphony, Đà Nẵng' },
    ctas: [
      { label: 'Xem căn đang bán', href: '/can-ho-hoa-xuan', budget: 'Mọi ngân sách', description: 'Danh sách căn hộ theo dự án.' },
      { label: 'Tính lợi suất', href: '/tien-ich/loi-suat-cho-thue', budget: 'Công cụ', description: 'So sánh dòng tiền từng căn.' },
    ],
    relatedPaths: ['/can-ho-hoa-xuan', '/can-ho-hoa-xuan/spana', '/can-ho-hoa-xuan/s-light', '/can-ho-hoa-xuan/cora', '/can-ho-hoa-xuan/fours'],
    catalogHref: '/can-ho-cao-cap-da-nang',
    minListingsForIndex: 0,
    uniqueContent: true,
  },
  {
    id: 'cho-thue',
    path: '/cho-thue',
    kind: 'rental',
    title: 'Cho thuê nhà đất Đà Nẵng',
    metaTitle: 'Cho thuê nhà đất Đà Nẵng: căn hộ, nhà phố 2026',
    metaDescription:
      'Cho thuê nhà đất Đà Nẵng: căn hộ, nhà phố, mặt bằng. Danh sách tồn kho thuê thật, giá thuê tham chiếu và checklist hợp đồng trước khi ký.',
    primaryKeyword: 'cho thuê nhà đất đà nẵng',
    eyebrow: 'Cho thuê · Tồn kho thật',
    intro:
      'Trang cho thuê chỉ hiển thị và chỉ được index khi có tồn kho thuê thật. Nội dung tập trung vào giá thuê theo loại hình, điều khoản hợp đồng và cách tính lợi suất cho chủ nhà.',
    sections: [
      {
        id: 'ton-kho',
        title: 'Tồn kho thuê và nguyên tắc hiển thị',
        paragraphs: [
          'Nhà đất cho thuê được cập nhật từ tin đăng thật. Khi số lượng tồn kho dưới 3, trang chuyển sang noindex để tránh tạo trang mỏng. Khi đủ dữ liệu, trang được index trở lại.',
        ],
      },
      {
        id: 'gia-thue',
        title: 'Mặt bằng giá thuê',
        paragraphs: [
          'Căn hộ 1–2 phòng ngủ phổ biến 8–18 triệu/tháng; nhà phố nguyên căn 12–25 triệu/tháng; mặt bằng kinh doanh tùy vị trí. Giá thực tế phụ thuộc nội thất, thời hạn hợp đồng và số tháng đặt cọc.',
        ],
      },
      {
        id: 'hop-dong',
        title: 'Checklist hợp đồng thuê',
        paragraphs: [
          'Ghi rõ thời hạn, giá thuê, tiền cọc, điều kiện tăng giá, trách nhiệm sửa chữa và phí quản lý. Với nhà phố kinh doanh, cần thêm điều khoản cải tạo và thời gian ân hạn.',
        ],
        bullets: [
          'Xác minh quyền cho thuê của người ký.',
          'Ghi rõ bên chịu phí quản lý, điện nước, thuế.',
          'Điều khoản chấm dứt và thời gian báo trước.',
        ],
      },
    ],
    highlights: ['Tồn kho thuê thật', 'Giá thuê tham chiếu', 'Checklist hợp đồng', 'Chỉ index khi đủ dữ liệu'],
    faqs: [
      { question: 'Vì sao trang cho thuê có thể không được index?', answer: 'Khi tồn kho thuê thật dưới 3 tin, trang được đặt noindex,follow để tránh trang mỏng. Khi đủ dữ liệu, trang được index lại.' },
      { question: 'Giá thuê nhà phố Đà Nẵng bao nhiêu?', answer: 'Nguyên căn phổ biến 12–25 triệu/tháng tùy vị trí và diện tích; mặt bằng kinh doanh có thể cao hơn.' },
      { question: 'Cần cọc bao nhiêu tháng khi thuê?', answer: 'Thông thường 1–2 tháng, có thể 3 tháng với mặt bằng kinh doanh. Cần ghi rõ trong hợp đồng.' },
    ],
    priceBlock: {
      asOf: PRICE_AS_OF,
      source: 'Tổng hợp tin cho thuê công khai trên House & Life tháng 11/2026',
      stats: [
        { label: 'Căn hộ 1–2PN', value: '8 – 18 triệu/tháng' },
        { label: 'Nhà phố nguyên căn', value: '12 – 25 triệu/tháng' },
        { label: 'Mặt bằng kinh doanh', value: 'Theo vị trí' },
      ],
      note: 'Giá thuê tham chiếu, chưa gồm phí quản lý và điện nước.',
    },
    map: NAM_HOA_XUAN_MAP,
    listingCriteria: { transaction: 'Cho thuê' },
    ctas: [
      { label: 'Căn hộ cho thuê', href: '/cho-thue?type=Căn%20Hộ', budget: '8–18 triệu/tháng', description: 'Căn hộ 1–2 phòng ngủ.' },
      { label: 'Nhà phố cho thuê', href: '/cho-thue?type=Nhà%20Phố', budget: '12–25 triệu/tháng', description: 'Nguyên căn, phù hợp ở và kinh doanh.' },
    ],
    relatedPaths: ['/can-ho-hoa-xuan', '/hoa-xuan', '/tien-ich/loi-suat-cho-thue', '/kien-thuc/kinh-nghiem-mua-ban'],
    catalogHref: '/bat-dong-san?ht=Cho%20thuê',
    minListingsForIndex: 3,
    uniqueContent: true,
  },
  ...buildMenuClusterPages(),
  ...buildKnowledgePages(),
  ...buildToolPages(),
  ...buildKhuVucPages(),
];

function buildMenuClusterPages(): PillarPageDef[] {
  const shared = {
    kind: 'cluster' as const,
    minListingsForIndex: 3,
    uniqueContent: true,
  };
  return [
    {
      ...shared,
      id: 'nha-dat-duoi-4-ty',
      path: '/nha-dat-duoi-4-ty',
      title: 'Nhà đất dưới 4 tỷ tại Đà Nẵng',
      metaTitle: 'Nhà đất dưới 4 tỷ Đà Nẵng: đất nền, nhà phố, căn hộ',
      metaDescription:
        'Danh sách nhà đất dưới 4 tỷ tại Đà Nẵng: đất nền, nhà phố và căn hộ còn hàng, kèm gợi ý kiểm tra pháp lý và ngân sách vay.',
      primaryKeyword: 'nhà đất dưới 4 tỷ đà nẵng',
      eyebrow: 'Nhà đất lẻ · Theo ngân sách',
      intro:
        'Nhóm tài sản dưới 4 tỷ phù hợp người mua ở lần đầu hoặc tích sản nhỏ. Trang chỉ hiển thị khi có đủ tin thật; mỗi tin đều cần kiểm tra pháp lý và hiện trạng trước khi đặt cọc.',
      sections: [
        {
          id: 'phu-hop',
          title: 'Phù hợp với ai',
          paragraphs: [
            'Với ngân sách dưới 4 tỷ, lựa chọn thường là đất nền khu ven, nhà phố nhỏ hoặc căn hộ. Cần cân đối giữa vị trí, diện tích và khả năng vay; tránh mua xa hạ tầng hoặc pháp lý chưa rõ để vừa ngân sách.',
          ],
        },
        {
          id: 'kiem-tra',
          title: 'Kiểm tra trước khi mua',
          paragraphs: [
            'Đối chiếu sổ, quy hoạch, hiện trạng và chi phí sang tên. Với nhà cần sửa, tính thêm ngân sách hoàn thiện. Với đất, kiểm tra đường vào và quy hoạch treo.',
          ],
        },
      ],
      highlights: ['Dưới 4 tỷ', 'Đất nền & nhà phố', 'Căn hộ', 'Có gợi ý pháp lý'],
      faqs: [
        { question: 'Dưới 4 tỷ có mua được nhà phố Đà Nẵng không?', answer: 'Có, thường ở khu ven hoặc diện tích nhỏ. Cần kiểm tra kỹ pháp lý và hiện trạng; không nên chọn nhà chưa hoàn công.' },
        { question: 'Có nên vay khi ngân sách dưới 4 tỷ?', answer: 'Có thể, nếu dòng tiền trả nợ dưới 40% thu nhập. Dùng công cụ khả năng vay để ước tính trước.' },
      ],
      ctas: [
        { label: 'Tính khả năng vay', href: '/tien-ich/kha-nang-vay', budget: 'Công cụ', description: 'Ước tính khoản vay theo thu nhập.' },
        { label: 'Xem đất nền', href: '/nam-hoa-xuan/dat-nen', budget: 'Theo khu vực', description: 'Quỹ hàng đã kiểm tra.' },
      ],
      relatedPaths: ['/tien-ich/kha-nang-vay', '/nam-hoa-xuan/dat-nen', '/can-ho-hoa-xuan', '/bat-dong-san'],
      catalogHref: '/bat-dong-san',
      listingCriteria: { transaction: 'Bán', priceRange: [0, 4] },
    },
    {
      ...shared,
      id: 'nha-o-ngay-duoi-6-ty',
      path: '/nha-o-ngay-duoi-6-ty',
      title: 'Nhà ở ngay dưới 6 tỷ',
      metaTitle: 'Nhà ở ngay dưới 6 tỷ Đà Nẵng: nhà phố, biệt thự nhỏ',
      metaDescription:
        'Nhà ở ngay dưới 6 tỷ tại Đà Nẵng: nhà phố, nhà xây sẵn có thể dọn vào ở, kèm lưu ý pháp lý và chi phí sửa chữa.',
      primaryKeyword: 'nhà ở ngay dưới 6 tỷ đà nẵng',
      eyebrow: 'Nhà đất lẻ · Ở ngay',
      intro:
        'Nhóm nhà xây sẵn trong ngân sách dưới 6 tỷ, phù hợp gia đình muốn chuyển vào ở nhanh. Vẫn cần kiểm tra hoàn công, hiện trạng và chi phí sửa chữa thực tế.',
      sections: [
        {
          id: 'tieu-chi',
          title: 'Tiêu chí nhà ở ngay',
          paragraphs: [
            'Nhà đã hoàn thiện, có thể ở hoặc chỉ sửa nhỏ. Ưu tiên pháp lý rõ, đường ô tô tiếp cận, không ngập và gần tiện ích thiết yếu. Diện tích nhỏ vẫn tốt hơn nhà xa hạ tầng.',
          ],
        },
        {
          id: 'chi-phi',
          title: 'Chi phí cần tính thêm',
          paragraphs: [
            'Ngoài giá mua, cần tính thuế phí sang tên, sửa chữa, nội thất và phí quản lý. Dùng công cụ thuế phí và chi phí xây nhà để lập ngân sách đầy đủ.',
          ],
        },
      ],
      highlights: ['Dưới 6 tỷ', 'Nhà xây sẵn', 'Vào ở nhanh', 'Có lưu ý pháp lý'],
      faqs: [
        { question: 'Nhà ở ngay dưới 6 tỷ thường ở khu nào?', answer: 'Tùy thời điểm và diện tích. Có thể gặp nhà phố nhỏ ở khu ven, nhà trong hẻm hoặc căn hộ. Cần khảo sát thực tế từng tin.' },
        { question: 'Có cần kiểm tra hoàn công không?', answer: 'Có. Nhà không hoàn công hoặc sai hiện trạng có thể gây khó khăn khi sang tên hoặc vay vốn.' },
      ],
      ctas: [
        { label: 'Tính thuế phí sang tên', href: '/tien-ich/thue-phi-sang-ten', budget: 'Công cụ', description: 'Ước tính chi phí giao dịch.' },
        { label: 'Xem nhà phố', href: '/nam-hoa-xuan/nha-pho', budget: 'Theo khu vực', description: 'Nhà phố đang bán.' },
      ],
      relatedPaths: ['/tien-ich/thue-phi-sang-ten', '/nam-hoa-xuan/nha-pho', '/hoa-xuan', '/bat-dong-san'],
      catalogHref: '/bat-dong-san',
      listingCriteria: { transaction: 'Bán', types: ['Nhà Phố', 'Biệt thự', 'Villa'], priceRange: [0, 6] },
    },
    {
      ...shared,
      id: 'cho-thue-can-ho',
      path: '/cho-thue/can-ho',
      parentPath: '/cho-thue',
      kind: 'rental',
      title: 'Căn hộ cho thuê Đà Nẵng',
      metaTitle: 'Căn hộ cho thuê Đà Nẵng: 1–2 phòng ngủ',
      metaDescription:
        'Căn hộ cho thuê Đà Nẵng: danh sách còn trống, giá thuê theo khu vực, lưu ý hợp đồng và chi phí sinh hoạt.',
      primaryKeyword: 'căn hộ cho thuê đà nẵng',
      eyebrow: 'Cho thuê · Căn hộ',
      intro:
        'Căn hộ cho thuê phù hợp người độc thân, gia đình nhỏ hoặc khách lưu trú dài hạn. Kiểm tra kỹ phí quản lý, tiện ích và điều khoản hợp đồng trước khi đặt cọc.',
      sections: [
        {
          id: 'chon-can-ho',
          title: 'Chọn căn hộ theo nhu cầu',
          paragraphs: [
            'Xác định số phòng ngủ, ngân sách và thời gian thuê trước khi xem. Ưu tiên tòa nhà có quản lý, an ninh và giao thông thuận tiện. Giá thuê thấp hơn nhiều thường đi kèm phí hoặc chất lượng khác biệt.',
          ],
        },
        {
          id: 'hop-dong',
          title: 'Điều khoản cần rõ',
          paragraphs: [
            'Ghi rõ tiền cọc, thời hạn, phí quản lý, điện nước, sửa chữa nhỏ và điều kiện chấm dứt trước hạn. Chụp lại hiện trạng khi nhận nhà.',
          ],
        },
      ],
      highlights: ['1–2 phòng ngủ', 'Còn trống', 'Có phí quản lý', 'Hợp đồng rõ ràng'],
      faqs: [
        { question: 'Giá thuê căn hộ Đà Nẵng bao nhiêu?', answer: 'Tùy khu vực và chất lượng, phổ biến 5–15 triệu/tháng. Cần cộng phí quản lý, điện nước và internet để so sánh đúng.' },
        { question: 'Có được làm hợp đồng ngắn hạn?', answer: 'Tùy chủ nhà. Nhiều nơi yêu cầu tối thiểu 6–12 tháng. Thỏa thuận rõ trước khi đặt cọc.' },
      ],
      ctas: [
        { label: 'Tính lợi suất cho thuê', href: '/tien-ich/loi-suat-cho-thue', budget: 'Công cụ', description: 'Dành cho nhà đầu tư.' },
        { label: 'Xem tất cả tin thuê', href: '/cho-thue', budget: 'Theo khu vực', description: 'Căn hộ, nhà phố, mặt bằng.' },
      ],
      relatedPaths: ['/cho-thue', '/tien-ich/loi-suat-cho-thue', '/can-ho-hoa-xuan'],
      catalogHref: '/cho-thue',
      listingCriteria: { transaction: 'Cho thuê', types: ['Căn Hộ'] },
    },
    {
      ...shared,
      id: 'cho-thue-nha-nguyen-can',
      path: '/cho-thue/nha-nguyen-can',
      parentPath: '/cho-thue',
      kind: 'rental',
      title: 'Nhà nguyên căn cho thuê',
      metaTitle: 'Nhà nguyên căn cho thuê Đà Nẵng',
      metaDescription:
        'Nhà nguyên căn cho thuê Đà Nẵng: nhà phố, nhà hẻm phù hợp gia đình ở hoặc kinh doanh nhỏ. Kèm lưu ý hợp đồng.',
      primaryKeyword: 'nhà nguyên căn cho thuê đà nẵng',
      eyebrow: 'Cho thuê · Nguyên căn',
      intro:
        'Nhà nguyên căn phù hợp gia đình cần không gian riêng hoặc kinh doanh nhỏ. Kiểm tra mục đích sử dụng, điện nước và quy định kinh doanh trước khi thuê.',
      sections: [
        {
          id: 'phu-hop',
          title: 'Phù hợp nhu cầu nào',
          paragraphs: [
            'Gia đình nhiều người, người cần chỗ đậu xe hoặc kinh doanh nhỏ tại nhà. Với kinh doanh, cần kiểm tra quy định phòng cháy, giấy phép và tiếng ồn với hàng xóm.',
          ],
        },
        {
          id: 'kiem-tra',
          title: 'Kiểm tra trước khi thuê',
          paragraphs: [
            'Xem hiện trạng điện, nước, mái, thoát nước và an ninh. Ghi rõ ai chịu chi phí sửa chữa lớn và thời gian báo trước khi chấm dứt hợp đồng.',
          ],
        },
      ],
      highlights: ['Nguyên căn', 'Gia đình ở', 'Kinh doanh nhỏ', 'Kiểm tra hiện trạng'],
      faqs: [
        { question: 'Thuê nhà nguyên căn có được cải tạo?', answer: 'Chỉ khi có thỏa thuận bằng văn bản với chủ nhà. Nên ghi rõ phạm vi cải tạo và xử lý khi hết hợp đồng.' },
        { question: 'Tiền cọc thường bao nhiêu?', answer: 'Phổ biến 1–3 tháng tiền thuê. Cần ghi rõ điều kiện hoàn cọc và khấu trừ.' },
      ],
      ctas: [
        { label: 'Xem tất cả tin thuê', href: '/cho-thue', budget: 'Theo khu vực', description: 'Căn hộ, nhà phố, mặt bằng.' },
        { label: 'Tính lợi suất cho thuê', href: '/tien-ich/loi-suat-cho-thue', budget: 'Công cụ', description: 'Dành cho nhà đầu tư.' },
      ],
      relatedPaths: ['/cho-thue', '/tien-ich/loi-suat-cho-thue', '/nam-hoa-xuan/nha-pho'],
      catalogHref: '/cho-thue',
      listingCriteria: { transaction: 'Cho thuê', types: ['Nhà Phố', 'Biệt thự', 'Villa'] },
    },
    {
      ...shared,
      id: 'cho-thue-gan-fpt',
      path: '/cho-thue/gan-fpt',
      parentPath: '/cho-thue',
      kind: 'rental',
      title: 'Cho thuê gần FPT và làng đại học',
      metaTitle: 'Cho thuê gần FPT City, làng đại học Đà Nẵng',
      metaDescription:
        'Nhà và căn hộ cho thuê gần FPT City, làng đại học và khu công nghệ phía tây Đà Nẵng. Phù hợp sinh viên, chuyên gia và gia đình trẻ.',
      primaryKeyword: 'cho thuê gần fpt city đà nẵng',
      eyebrow: 'Cho thuê · Gần FPT',
      intro:
        'Khu vực gần FPT City và làng đại học có nhu cầu thuê ổn định từ sinh viên, giảng viên và chuyên gia. Trang chỉ mở khi có tin thuê thật trong khu vực.',
      sections: [
        {
          id: 'nhu-cau',
          title: 'Nhu cầu thuê',
          paragraphs: [
            'Sinh viên ưu tiên giá và khoảng cách tới trường; chuyên gia ưu tiên an ninh, chỗ đậu xe và internet. Căn hộ dịch vụ và nhà nguyên căn đều có nhu cầu.',
          ],
        },
        {
          id: 'luu-y',
          title: 'Lưu ý khi thuê',
          paragraphs: [
            'Kiểm tra thời gian di chuyển thực tế vào giờ cao điểm, không chỉ khoảng cách trên bản đồ. Xác nhận phí gửi xe, internet và điện nước.',
          ],
        },
      ],
      highlights: ['Gần FPT', 'Làng đại học', 'Căn hộ dịch vụ', 'Nhà nguyên căn'],
      faqs: [
        { question: 'Thuê gần FPT nên chọn khu nào?', answer: 'Tùy ngân sách: khu gần trường thuận tiện đi bộ; xa hơn một chút thường rẻ hơn nhưng cần phương tiện.' },
        { question: 'Có tin thuê nào chưa?', answer: 'Mục này chỉ hiển thị khi có đủ tin thật. Nếu chưa thấy, liên hệ để nhận danh sách cập nhật.' },
      ],
      ctas: [
        { label: 'Xem khu vực FPT', href: '/fpt-city-va-lang-dai-hoc', budget: 'Khu vực', description: 'Thông tin hạ tầng và nhà đất.' },
        { label: 'Xem tất cả tin thuê', href: '/cho-thue', budget: 'Theo khu vực', description: 'Căn hộ, nhà phố, mặt bằng.' },
      ],
      relatedPaths: ['/cho-thue', '/fpt-city-va-lang-dai-hoc', '/kien-thuc/ha-tang'],
      catalogHref: '/cho-thue',
      listingCriteria: {
        transaction: 'Cho thuê',
        keywordAny: ['fpt', 'làng đại học', 'làng đại hoc', 'hòa quý', 'hoà quý'],
      },
    },
  ];
}

function buildKnowledgePages(): PillarPageDef[] {
  const base = '/kien-thuc';
  const shared = {
    kind: 'knowledge' as const,
    minListingsForIndex: 0,
    uniqueContent: true,
  };
  return [
    {
      ...shared,
      id: 'kien-thuc',
      path: base,
      title: 'Kiến thức BĐS Đà Nẵng',
      metaTitle: 'Kiến thức BĐS Đà Nẵng: pháp lý, giá, hạ tầng 2026',
      metaDescription:
        'Kiến thức bất động sản Đà Nẵng: pháp lý, giá thị trường, hạ tầng, phong thủy chọn nhà và kinh nghiệm mua bán thực tế cho người mua ở và nhà đầu tư.',
      primaryKeyword: 'kiến thức bất động sản đà nẵng',
      eyebrow: 'Kiến thức',
      intro:
        'Thư viện kiến thức BĐS Đà Nẵng được biên soạn cho người mua ở và nhà đầu tư: pháp lý, giá thị trường, hạ tầng, phong thủy và kinh nghiệm giao dịch. Mỗi bài đều có nguồn, ngày cập nhật và liên kết tới khu vực/tin liên quan.',
      sections: [
        {
          id: 'nhom-kien-thuc',
          title: 'Năm nhóm kiến thức cốt lõi',
          paragraphs: [
            'Pháp lý giúp tránh rủi ro trước khi cọc. Giá thị trường giúp trả đúng. Hạ tầng giúp nhìn dư địa tăng giá. Phong thủy là yếu tố tham khảo khi chọn hướng. Kinh nghiệm mua bán giúp quy trình giao dịch an toàn.',
          ],
        },
      ],
      highlights: ['Pháp lý', 'Giá thị trường', 'Hạ tầng', 'Phong thủy', 'Kinh nghiệm'],
      faqs: [
        { question: 'Nên đọc gì trước khi mua nhà đất?', answer: 'Bắt đầu với pháp lý và giá thị trường, sau đó xem hạ tầng và kinh nghiệm giao dịch. Với người mua ở, phong thủy là yếu tố tham khảo thêm.' },
        { question: 'Kiến thức có được cập nhật không?', answer: 'Có. Mỗi bài có ngày cập nhật và nguồn tham chiếu. Khi chính sách hoặc dữ liệu giá thay đổi, nội dung sẽ được điều chỉnh.' },
      ],
      ctas: [
        { label: 'Xem pháp lý mua đất', href: '/kien-thuc/phap-ly', budget: 'Bắt buộc', description: 'Checklist trước khi đặt cọc.' },
        { label: 'Công cụ tính toán', href: '/tien-ich', budget: 'Miễn phí', description: 'Lãi vay, thuế phí, lợi suất.' },
      ],
      relatedPaths: ['/kien-thuc/phap-ly', '/kien-thuc/gia-thi-truong', '/kien-thuc/ha-tang', '/kien-thuc/phong-thuy', '/kien-thuc/kinh-nghiem-mua-ban', '/tien-ich'],
    },
    {
      ...shared,
      id: 'kien-thuc-phap-ly',
      path: `${base}/phap-ly`,
      parentPath: base,
      title: 'Pháp lý mua nhà đất',
      metaTitle: 'Pháp lý mua nhà đất Đà Nẵng: checklist A–Z 2026',
      metaDescription:
        'Pháp lý mua nhà đất Đà Nẵng: kiểm tra quy hoạch, sổ hồng, thế chấp, hợp đồng đặt cọc và thủ tục sang tên. Checklist thực tế trước khi xuống tiền.',
      primaryKeyword: 'pháp lý mua nhà đất',
      eyebrow: 'Kiến thức · Pháp lý',
      intro:
        'Phần lớn rủi ro nhà đất nằm ở pháp lý. Bài viết này đi theo thứ tự từ kiểm tra quy hoạch, đối chiếu sổ, xác minh chủ sở hữu đến hợp đồng đặt cọc và sang tên, kèm các điểm cần ghi rõ trong hợp đồng.',
      sections: [
        {
          id: 'quy-hoach',
          title: '1. Kiểm tra quy hoạch',
          paragraphs: [
            'Quy hoạch 1/500 hoặc 1/2000 cho biết chức năng đất, chỉ giới xây dựng và hạ tầng. Cần đối chiếu vị trí lô với bản đồ quy hoạch và hỏi cơ quan quản lý nếu có nghi vấn.',
          ],
        },
        {
          id: 'so-hong',
          title: '2. Đối chiếu sổ và hiện trạng',
          paragraphs: [
            'Kiểm tra diện tích, chiều ngang, hướng, mục đích sử dụng, thời hạn sở hữu và tình trạng thế chấp. Với nhà xây dựng, đối chiếu giấy phép và bản vẽ hoàn công.',
          ],
        },
        {
          id: 'dat-coc',
          title: '3. Hợp đồng đặt cọc và sang tên',
          paragraphs: [
            'Hợp đồng đặt cọc phải ghi rõ giá, thời hạn thanh toán, điều kiện hoàn cọc và trách nhiệm hai bên. Công chứng hợp đồng mua bán, kê khai thuế và làm thủ tục sang tên theo quy định.',
          ],
          bullets: [
            'Không chuyển tiền trước khi xác minh chủ sở hữu.',
            'Ghi rõ phí sang tên, thuế và ngày bàn giao.',
            'Giữ lại biên nhận thanh toán và hồ sơ công chứng.',
          ],
        },
      ],
      highlights: ['Quy hoạch', 'Sổ hồng', 'Đặt cọc', 'Sang tên'],
      faqs: [
        { question: 'Mua đất chưa có sổ có nên không?', answer: 'Rủi ro cao. Nếu mua, cần kiểm tra hợp đồng với chủ đầu tư, tiến độ cấp sổ và điều khoản phạt. Tốt nhất nên chờ sổ hoặc có bảo lãnh rõ ràng.' },
        { question: 'Công chứng hợp đồng đặt cọc có bắt buộc không?', answer: 'Không bắt buộc với đặt cọc, nhưng nên công chứng để tăng giá trị pháp lý và giảm tranh chấp.' },
        { question: 'Ai chịu thuế khi mua bán nhà đất?', answer: 'Thông thường bên bán chịu thuế thu nhập cá nhân, bên mua chịu lệ phí trước bạ và phí công chứng. Hai bên có thể thỏa thuận khác nhưng phải ghi rõ trong hợp đồng.' },
      ],
      ctas: [
        { label: 'Tính thuế phí sang tên', href: '/tien-ich/thue-phi-sang-ten', budget: 'Công cụ', description: 'Ước tính chi phí giao dịch.' },
        { label: 'Xem đất nền đang bán', href: '/nam-hoa-xuan/dat-nen', budget: 'Theo khu vực', description: 'Quỹ hàng đã kiểm tra pháp lý.' },
      ],
      relatedPaths: ['/kien-thuc', '/kien-thuc/gia-thi-truong', '/kien-thuc/kinh-nghiem-mua-ban', '/tien-ich/thue-phi-sang-ten', '/nam-hoa-xuan'],
    },
    {
      ...shared,
      id: 'kien-thuc-gia-thi-truong',
      path: `${base}/gia-thi-truong`,
      parentPath: base,
      title: 'Giá thị trường BĐS Đà Nẵng',
      metaTitle: 'Giá BĐS Đà Nẵng 2026: cách đọc giá theo khu vực',
      metaDescription:
        'Cách đọc giá thị trường BĐS Đà Nẵng: giá/m² theo khu vực, nguồn dữ liệu, yếu tố làm chênh giá và sai lầm thường gặp khi so sánh giá.',
      primaryKeyword: 'giá thị trường bất động sản đà nẵng',
      eyebrow: 'Kiến thức · Giá thị trường',
      intro:
        'Giá thị trường không phải một con số duy nhất. Bài viết hướng dẫn cách đọc giá/m² theo khu vực, loại hình và loại đường, kèm nguồn dữ liệu và các sai lầm thường gặp.',
      sections: [
        {
          id: 'doc-gia',
          title: 'Đọc giá theo khu vực và loại hình',
          paragraphs: [
            'Cùng một quận, giá đất nền ven sông, nhà phố nội khu và căn hộ cao cấp khác nhau hoàn toàn. Luôn tách loại hình trước khi so sánh, sau đó quy về giá/m².',
          ],
        },
        {
          id: 'nguon',
          title: 'Nguồn dữ liệu và ngày cập nhật',
          paragraphs: [
            'Dữ liệu giá nên có ngày cập nhật và nguồn thu thập. Giá tin đăng khác giá giao dịch; giá giao dịch khác giá chào bán. Nên đối chiếu ít nhất hai nguồn trước khi kết luận.',
          ],
        },
        {
          id: 'sai-lam',
          title: 'Sai lầm thường gặp',
          paragraphs: [
            'Lấy lô đắt nhất làm chuẩn, bỏ qua chiều ngang, không kiểm tra quy hoạch hoặc so sánh nhà cũ với nhà mới cùng diện tích đất. Những lỗi này dẫn đến trả giá cao hơn mặt bằng.',
          ],
        },
      ],
      highlights: ['Giá/m²', 'Nguồn dữ liệu', 'Ngày cập nhật', 'Sai lầm so sánh'],
      faqs: [
        { question: 'Giá tin đăng có phải giá giao dịch?', answer: 'Không. Giá tin đăng thường cao hơn giá chốt. Cần khảo sát giao dịch thực tế cùng khu vực.' },
        { question: 'Làm sao biết giá/m² hợp lý?', answer: 'So sánh ít nhất 3 sản phẩm cùng loại, cùng đường hoặc cùng dự án, quy về giá/m² và điều chỉnh theo hướng, view, pháp lý.' },
      ],
      ctas: [
        { label: 'Xem giá đất Nam Hòa Xuân', href: '/nam-hoa-xuan/gia-dat', budget: 'Có nguồn', description: 'Bảng giá có ngày cập nhật.' },
        { label: 'Tính giá/m²', href: '/tien-ich/gia-m2', budget: 'Công cụ', description: 'Quy đổi nhanh.' },
      ],
      relatedPaths: ['/kien-thuc', '/kien-thuc/phap-ly', '/nam-hoa-xuan/gia-dat', '/tien-ich/gia-m2'],
    },
    {
      ...shared,
      id: 'kien-thuc-ha-tang',
      path: `${base}/ha-tang`,
      parentPath: base,
      title: 'Hạ tầng và giá trị BĐS',
      metaTitle: 'Hạ tầng Đà Nẵng 2026: tác động tới giá BĐS',
      metaDescription:
        'Hạ tầng Đà Nẵng và tác động tới giá BĐS: cầu, đường ven sông, khu công nghệ, trường học. Cách đánh giá dư địa tăng giá theo tiến độ thực tế.',
      primaryKeyword: 'hạ tầng đà nẵng bất động sản',
      eyebrow: 'Kiến thức · Hạ tầng',
      intro:
        'Hạ tầng chỉ tạo giá trị khi đi vào vận hành thực tế. Bài viết phân loại hạ tầng đang thi công, đã hoàn thành và mới quy hoạch, kèm cách đánh giá tác động tới từng khu vực.',
      sections: [
        {
          id: 'phan-loai',
          title: 'Phân loại hạ tầng theo mức độ chắc chắn',
          paragraphs: [
            'Hạ tầng đã hoàn thành tác động ngay vào giá. Hạ tầng đang thi công tạo kỳ vọng nhưng còn rủi ro tiến độ. Hạ tầng mới quy hoạch chỉ nên tính là yếu tố tham khảo, không nên trả giá trước.',
          ],
        },
        {
          id: 'khu-vuc',
          title: 'Tác động tới Nam Đà Nẵng',
          paragraphs: [
            'Các trục ven sông, cầu kết nối và khu công nghệ phía tây tác động trực tiếp tới Hòa Xuân, Nam Hòa Xuân và FPT City. Mức tác động phụ thuộc khoảng cách thực tế và khả năng tiếp cận.',
          ],
        },
      ],
      highlights: ['Đang thi công', 'Đã hoàn thành', 'Mới quy hoạch', 'Dư địa tăng giá'],
      faqs: [
        { question: 'Có nên mua đất theo quy hoạch hạ tầng?', answer: 'Chỉ nên mua khi pháp lý rõ và giá chưa phản ánh quá nhiều kỳ vọng. Hạ tầng mới quy hoạch có thể chậm tiến độ nhiều năm.' },
        { question: 'Hạ tầng nào tác động mạnh nhất?', answer: 'Cầu, trục đường chính và khu công nghệ/trường học có tác động mạnh nhất vì thay đổi khả năng tiếp cận và nhu cầu thuê.' },
      ],
      ctas: [
        { label: 'Xem BĐS FPT City', href: '/fpt-city-va-lang-dai-hoc', budget: 'Theo khu vực', description: 'Khu vực hưởng lợi hạ tầng phía tây.' },
        { label: 'Đọc giá thị trường', href: '/kien-thuc/gia-thi-truong', budget: 'Kiến thức', description: 'Cách đọc giá theo khu vực.' },
      ],
      relatedPaths: ['/kien-thuc', '/kien-thuc/gia-thi-truong', '/fpt-city-va-lang-dai-hoc', '/nam-hoa-xuan'],
    },
    {
      ...shared,
      id: 'kien-thuc-phong-thuy',
      path: `${base}/phong-thuy`,
      parentPath: base,
      title: 'Phong thủy chọn nhà, chọn hướng',
      metaTitle: 'Phong thủy chọn nhà: hướng nhà theo tuổi (tham khảo)',
      metaDescription:
        'Phong thủy chọn nhà và chọn hướng theo tuổi: nguyên tắc tham khảo, cách kết hợp với điều kiện thực tế và lưu ý không thay thế tư vấn chuyên môn.',
      primaryKeyword: 'phong thủy chọn nhà',
      eyebrow: 'Kiến thức · Phong thủy',
      intro:
        'Phong thủy là yếu tố tham khảo khi chọn hướng nhà, không thay thế pháp lý hay điều kiện sử dụng thực tế. Bài viết tổng hợp nguyên tắc cơ bản và cách cân bằng với ánh sáng, thông gió và công năng.',
      sections: [
        {
          id: 'nguyen-tac',
          title: 'Nguyên tắc tham khảo',
          paragraphs: [
            'Hướng nhà, hướng bếp và bố trí không gian được nhiều gia đình quan tâm. Tuy nhiên, ánh sáng tự nhiên, thông gió, phòng cháy và công năng sử dụng vẫn là yếu tố quyết định chất lượng sống.',
          ],
        },
        {
          id: 'ket-hop',
          title: 'Kết hợp với điều kiện thực tế',
          paragraphs: [
            'Nếu hướng nhà chưa hợp tuổi nhưng vị trí, pháp lý và công năng tốt, có thể điều chỉnh bằng bố trí nội thất. Không nên từ chối một tài sản tốt chỉ vì một yếu tố phong thủy chưa hoàn hảo.',
          ],
        },
      ],
      highlights: ['Hướng nhà', 'Ánh sáng', 'Thông gió', 'Công năng'],
      faqs: [
        { question: 'Hướng nhà theo tuổi có chính xác tuyệt đối?', answer: 'Không. Đây là yếu tố tham khảo. Cần cân bằng với pháp lý, vị trí, ánh sáng và công năng sử dụng.' },
        { question: 'Có công cụ tính hướng nhà theo tuổi không?', answer: 'Có, House & Life cung cấp công cụ tham khảo tại /tien-ich/huong-nha-theo-tuoi kèm disclaimer.' },
      ],
      ctas: [
        { label: 'Tính hướng nhà theo tuổi', href: '/tien-ich/huong-nha-theo-tuoi', budget: 'Công cụ', description: 'Tham khảo nhanh theo năm sinh.' },
        { label: 'Xem nhà phố đang bán', href: '/nam-hoa-xuan/nha-pho', budget: 'Theo khu vực', description: 'Chọn nhà theo hướng thực tế.' },
      ],
      relatedPaths: ['/kien-thuc', '/kien-thuc/kinh-nghiem-mua-ban', '/tien-ich/huong-nha-theo-tuoi', '/nam-hoa-xuan/nha-pho'],
    },
    {
      ...shared,
      id: 'kien-thuc-kinh-nghiem',
      path: `${base}/kinh-nghiem-mua-ban`,
      parentPath: base,
      title: 'Kinh nghiệm mua bán nhà đất',
      metaTitle: 'Kinh nghiệm mua bán nhà đất Đà Nẵng thực tế',
      metaDescription:
        'Kinh nghiệm mua bán nhà đất Đà Nẵng: khảo sát thực địa, thương lượng, đặt cọc, kiểm tra pháp lý và xử lý các tình huống thường gặp.',
      primaryKeyword: 'kinh nghiệm mua bán nhà đất',
      eyebrow: 'Kiến thức · Kinh nghiệm',
      intro:
        'Mua bán nhà đất là giao dịch lớn; phần lớn rủi ro đến từ thiếu thông tin và thiếu kiểm tra. Bài viết tổng hợp kinh nghiệm thực tế từ khảo sát, thương lượng đến đặt cọc và bàn giao.',
      sections: [
        {
          id: 'khao-sat',
          title: 'Khảo sát thực địa',
          paragraphs: [
            'Đi xem ít nhất hai lần ở hai thời điểm khác nhau, ưu tiên sau mưa lớn để kiểm tra ngập. Quan sát hàng xóm, giao thông, tiếng ồn và hạ tầng xung quanh.',
          ],
        },
        {
          id: 'thuong-luong',
          title: 'Thương lượng và đặt cọc',
          paragraphs: [
            'Chuẩn bị dữ liệu so sánh giá cùng đường trước khi thương lượng. Đặt cọc với điều khoản rõ ràng, thời hạn công chứng và điều kiện hoàn cọc nếu phát hiện vấn đề pháp lý.',
          ],
        },
        {
          id: 'ban-giao',
          title: 'Bàn giao và sau giao dịch',
          paragraphs: [
            'Kiểm tra đồng hồ điện nước, phí quản lý, thuế và các khoản nợ trước khi nhận nhà. Lưu giữ đầy đủ hồ sơ công chứng và biên nhận thanh toán.',
          ],
        },
      ],
      highlights: ['Khảo sát 2 lần', 'So sánh giá cùng đường', 'Điều khoản cọc', 'Bàn giao sạch nợ'],
      faqs: [
        { question: 'Nên đặt cọc bao nhiêu?', answer: 'Thông thường 5–10% giá trị, ghi rõ điều kiện hoàn cọc và thời hạn công chứng.' },
        { question: 'Có nên mua qua nhiều môi giới?', answer: 'Nên xác minh thông tin và giá từ nhiều nguồn. Không nên đặt cọc khi chưa gặp chủ sở hữu hoặc người được ủy quyền hợp pháp.' },
        { question: 'Làm gì nếu phát hiện tranh chấp sau khi mua?', answer: 'Liên hệ ngay luật sư và cơ quan chức năng; giữ đầy đủ hồ sơ giao dịch. Phòng ngừa bằng kiểm tra pháp lý trước khi cọc là quan trọng nhất.' },
      ],
      ctas: [
        { label: 'Checklist pháp lý', href: '/kien-thuc/phap-ly', budget: 'Bắt buộc', description: 'Kiểm tra trước khi đặt cọc.' },
        { label: 'Xem nhà đất đang bán', href: '/nam-hoa-xuan', budget: 'Theo khu vực', description: 'Quỹ hàng nhà đất lẻ.' },
      ],
      relatedPaths: ['/kien-thuc', '/kien-thuc/phap-ly', '/nam-hoa-xuan', '/tien-ich/thue-phi-sang-ten'],
    },
    {
      ...shared,
      id: 'kien-thuc-dau-tu-cho-thue',
      path: `${base}/dau-tu-cho-thue`,
      parentPath: base,
      title: 'Đầu tư cho thuê: dòng tiền và rủi ro',
      metaTitle: 'Đầu tư cho thuê BĐS Đà Nẵng: dòng tiền, lợi suất',
      metaDescription:
        'Hướng dẫn đầu tư cho thuê BĐS Đà Nẵng: chọn loại hình, tính lợi suất, chi phí vận hành, tỷ lệ trống và rủi ro cần dự phòng.',
      primaryKeyword: 'đầu tư cho thuê bất động sản',
      eyebrow: 'Kiến thức · Đầu tư cho thuê',
      intro:
        'Đầu tư cho thuê không chỉ là mua nhà rồi tìm khách. Bài viết đi qua chọn loại hình, tính lợi suất thực, chi phí vận hành và các rủi ro thường gặp để dòng tiền bền vững.',
      sections: [
        {
          id: 'chon-loai-hinh',
          title: 'Chọn loại hình theo dòng tiền',
          paragraphs: [
            'Căn hộ dễ cho thuê và ít sửa chữa hơn nhưng lợi suất thường thấp hơn. Nhà nguyên căn cho thuê được giá cao hơn nhưng chi phí sửa chữa và rủi ro trống lớn hơn. Căn hộ dịch vụ cần quản lý vận hành chuyên nghiệp.',
          ],
        },
        {
          id: 'tinh-loi-suat',
          title: 'Tính lợi suất thực',
          paragraphs: [
            'Dùng lợi suất ròng sau khi trừ chi phí quản lý, sửa chữa, thuế và tỷ lệ trống. Không cộng kỳ vọng tăng giá vào lợi suất cho thuê. So sánh với lãi tiết kiệm và rủi ro vận hành.',
          ],
          bullets: [
            'Dự phòng 1–2 tháng trống mỗi năm.',
            'Tính chi phí nội thất ban đầu và thay thế định kỳ.',
            'Kiểm tra quy định cho thuê, phòng cháy và đăng ký tạm trú.',
          ],
        },
        {
          id: 'rui-ro',
          title: 'Rủi ro cần dự phòng',
          paragraphs: [
            'Khách thuê không ổn định, hư hỏng tài sản, chậm thanh toán và thay đổi quy định là các rủi ro chính. Hợp đồng rõ ràng, kiểm tra khách thuê và quỹ dự phòng giúp giảm thiệt hại.',
          ],
        },
      ],
      highlights: ['Lợi suất ròng', 'Chi phí vận hành', 'Tỷ lệ trống', 'Hợp đồng rõ'],
      faqs: [
        { question: 'Lợi suất cho thuê bao nhiêu là đủ?', answer: 'Tùy rủi ro và chi phí vốn. Nên so sánh với lãi tiết kiệm cộng phần bù rủi ro vận hành; đừng chỉ nhìn yield gộp.' },
        { question: 'Có nên cho thuê ngắn hạn?', answer: 'Lợi suất có thể cao hơn nhưng cần quản lý vận hành, pháp lý lưu trú và tỷ lệ trống cao hơn. Không phù hợp người không có thời gian.' },
      ],
      ctas: [
        { label: 'Tính lợi suất cho thuê', href: '/tien-ich/loi-suat-cho-thue', budget: 'Công cụ', description: 'Tính yield gộp và ròng.' },
        { label: 'Xem tin cho thuê', href: '/cho-thue', budget: 'Theo khu vực', description: 'Nguồn hàng thuê thực tế.' },
      ],
      relatedPaths: ['/kien-thuc', '/tien-ich/loi-suat-cho-thue', '/cho-thue', '/kien-thuc/phap-ly'],
    },
  ];
}

function buildToolPages(): PillarPageDef[] {
  const groupByToolId = new Map<string, string>();
  TOOL_GROUPS.forEach(group => {
    group.tools.forEach(tool => groupByToolId.set(tool.id, group.title));
  });

  const hub: PillarPageDef = {
    id: 'tien-ich',
    path: TOOL_BASE,
    kind: 'tool',
    title: 'Tiện ích BĐS: công cụ tính toán, phong thủy và sale',
    metaTitle: 'Tiện ích BĐS: lãi vay, thuế phí, phong thủy, lịch âm',
    metaDescription:
      'Bộ công cụ BĐS miễn phí: tính lãi vay, thuế phí sang tên, giá/m², lợi suất cho thuê, chi phí xây nhà, khả năng vay, phong thủy, lịch âm dương và công cụ sale.',
    primaryKeyword: 'công cụ tính toán bất động sản',
    eyebrow: 'Tiện ích · Miễn phí',
    intro:
      'Bốn nhóm công cụ giúp người mua, nhà đầu tư và sale xử lý nhanh các con số và thông tin thường gặp: tài chính, phong thủy tham khảo, lịch/tử vi tham khảo và công cụ sale. Mọi phép tính chạy trên trình duyệt; dữ liệu ngày sinh không được lưu.',
    sections: [
      {
        id: 'bon-nhom',
        title: 'Bốn nhóm công cụ',
        paragraphs: [
          'Nhóm tài chính xử lý lãi vay, thuế phí, giá/m², lợi suất và chi phí xây dựng. Nhóm phong thủy và lịch/tử vi chỉ mang tính tham khảo. Nhóm sale giúp tạo tin, so sánh tài sản và rà soát pháp lý trước khi đăng bán.',
        ],
      },
      {
        id: 'nguyen-tac',
        title: 'Nguyên tắc công bố',
        paragraphs: [
          'Mỗi công cụ nêu công thức hoặc cách tính, có ví dụ và disclaimer. Kết quả không thay thế báo giá ngân hàng, cơ quan thuế, chuyên gia phong thủy hay tư vấn pháp lý.',
          'Dữ liệu nhập được xử lý phía client. Công cụ không yêu cầu đăng nhập và không lưu dữ liệu cá nhân nếu người dùng không chủ động gửi qua form liên hệ.',
        ],
      },
    ],
    highlights: ['Tài chính', 'Phong thủy', 'Lịch & tử vi', 'Công cụ sale'],
    faqs: [
      { question: 'Công cụ có thu phí không?', answer: 'Không. Tất cả công cụ miễn phí và không yêu cầu đăng ký.' },
      { question: 'Kết quả có chính xác tuyệt đối?', answer: 'Không. Kết quả là ước tính theo công thức công bố. Con số thực tế phụ thuộc ngân hàng, cơ quan thuế, chủ tài sản và điều kiện giao dịch cụ thể.' },
      { question: 'Dữ liệu ngày sinh có được lưu?', answer: 'Không. Công cụ phong thủy và tử vi xử lý ngay trên trình duyệt, không gửi dữ liệu lên máy chủ.' },
    ],
    ctas: [
      { label: 'Tính lãi vay', href: `${TOOL_BASE}/tinh-lai-vay`, budget: 'Tài chính', description: 'Ước tính trả góp hàng tháng.' },
      { label: 'Tính thuế phí sang tên', href: `${TOOL_BASE}/thue-phi-sang-ten`, budget: 'Tài chính', description: 'Chi phí giao dịch.' },
      { label: 'Xem ngày tốt', href: `${TOOL_BASE}/ngay-tot`, budget: 'Tham khảo', description: 'Động thổ, nhập trạch, ký hợp đồng.' },
    ],
    relatedPaths: [
      '/kien-thuc/phap-ly',
      '/kien-thuc/phong-thuy',
      '/nam-hoa-xuan',
      '/cho-thue',
    ],
    minListingsForIndex: 0,
    uniqueContent: true,
  };

  const toolPages = TOOL_DEFS.map<PillarPageDef>(tool => ({
    id: `tool-${tool.id}`,
    path: `${TOOL_BASE}/${tool.slug}`,
    kind: 'tool',
    parentPath: TOOL_BASE,
    title: tool.title,
    metaTitle: tool.metaTitle,
    metaDescription: tool.metaDescription,
    primaryKeyword: tool.primaryKeyword,
    eyebrow: `Tiện ích · ${groupByToolId.get(tool.id) || 'Công cụ'}`,
    toolId: tool.id,
    intro: tool.intro,
    sections: tool.sections,
    highlights: tool.highlights,
    faqs: tool.faqs,
    ctas: [
      {
        label: tool.searchLabel,
        href: tool.searchHref,
        budget: 'Xem tin',
        description: 'Áp dụng kết quả vào danh sách phù hợp.',
      },
      {
        label: 'Xem tất cả công cụ',
        href: TOOL_BASE,
        budget: 'Miễn phí',
        description: 'Tài chính, phong thủy, lịch và công cụ sale.',
      },
    ],
    relatedPaths: tool.relatedPaths,
    minListingsForIndex: 0,
    uniqueContent: true,
  }));

  return [hub, ...toolPages];
}

function buildKhuVucPages(): PillarPageDef[] {
  const shared = {
    kind: 'area' as const,
    minListingsForIndex: 3,
    uniqueContent: true,
  };
  return [
    {
      id: 'khu-vuc',
      path: '/khu-vuc',
      kind: 'area-hub',
      title: 'BĐS theo khu vực',
      metaTitle: 'BĐS theo khu vực: Đà Nẵng & Quảng Nam',
      metaDescription:
        'Danh mục BĐS theo khu vực Đà Nẵng và Quảng Nam. Mỗi khu vực chỉ được index khi có đủ tin thật và nội dung độc nhất.',
      primaryKeyword: 'bất động sản theo khu vực',
      eyebrow: 'Khu vực',
      intro:
        'Danh mục khu vực dành cho nhu cầu mở rộng của sale Đà Nẵng và toàn quốc. Khu vực ít tin được đặt noindex cho tới khi đủ dữ liệu, tránh tạo trang mỏng.',
      sections: [
        {
          id: 'nguyen-tac',
          title: 'Nguyên tắc hiển thị',
          paragraphs: [
            'Mỗi khu vực cần tối thiểu 3 tin còn hàng và nội dung độc nhất để được index. Khu vực chưa đủ dữ liệu vẫn có thể xem nhưng ở chế độ noindex,follow.',
          ],
        },
      ],
      highlights: ['Đà Nẵng', 'Quảng Nam', 'Index theo ngưỡng tin', 'Nội dung độc nhất'],
      faqs: [
        { question: 'Vì sao một số khu vực không được index?', answer: 'Khi chưa đủ 3 tin còn hàng hoặc thiếu nội dung độc nhất, khu vực được noindex để tránh trang mỏng.' },
      ],
      ctas: [
        { label: 'Hòa Xuân', href: '/khu-vuc/da-nang/hoa-xuan', budget: 'Đà Nẵng', description: 'Nhà phố, đất nền.' },
        { label: 'Ngũ Hành Sơn', href: '/khu-vuc/da-nang/ngu-hanh-son', budget: 'Đà Nẵng', description: 'Đất nền, ven biển.' },
      ],
      relatedPaths: ['/khu-vuc/da-nang/hoa-xuan', '/khu-vuc/da-nang/ngu-hanh-son', '/khu-vuc/da-nang/son-tra', '/khu-vuc/da-nang/hai-chau', '/khu-vuc/quang-nam/dien-ban'],
      minListingsForIndex: 0,
      uniqueContent: true,
    },
    {
      ...shared,
      id: 'khu-vuc-hoa-xuan',
      path: '/khu-vuc/da-nang/hoa-xuan',
      parentPath: '/khu-vuc',
      title: 'BĐS Hòa Xuân, Đà Nẵng',
      metaTitle: 'BĐS Hòa Xuân, Đà Nẵng: nhà phố & đất nền',
      metaDescription:
        'BĐS khu vực Hòa Xuân, Đà Nẵng: nhà phố, đất nền, giá tham chiếu và tin đang bán. Khu vực được index khi đủ dữ liệu.',
      primaryKeyword: 'bất động sản hòa xuân đà nẵng',
      eyebrow: 'Khu vực · Đà Nẵng',
      intro:
        'Trang khu vực Hòa Xuân dành cho nhu cầu tìm nhà đất theo vị trí. Nội dung tập trung vào hạ tầng, giá và các phân khu có nguồn hàng thật.',
      sections: [
        {
          id: 'tong-quan',
          title: 'Tổng quan',
          paragraphs: [
            'Hòa Xuân là khu đô thị phía nam Đà Nẵng, kết nối trung tâm qua hai cầu. Khu vực có nhà phố, đất nền và mặt bằng kinh doanh.',
          ],
        },
      ],
      highlights: ['Nhà phố', 'Đất nền', 'Ven sông', 'Gần trung tâm'],
      faqs: [
        { question: 'Hòa Xuân có đáng mua ở thời điểm hiện tại?', answer: 'Tùy nhu cầu và ngân sách. Nên so sánh giá/m² cùng đường và kiểm tra pháp lý từng lô.' },
      ],
      priceBlock: {
        asOf: PRICE_AS_OF,
        source: PRICE_SOURCE,
        stats: [{ label: 'Đất nền', value: '30 – 50 triệu/m²' }, { label: 'Nhà phố', value: '4,5 – 8,0 tỷ' }],
      },
      map: { lat: 15.9975, lng: 108.216, zoom: 13, label: 'Hòa Xuân, Đà Nẵng' },
      listingCriteria: { areas: ['hoa-xuan', 'nam-hoa-xuan'], transaction: 'Bán' },
      ctas: [
        { label: 'Xem tin Hòa Xuân', href: '/bat-dong-san?district=hoa-xuan', budget: 'Mọi ngân sách', description: 'Danh sách đang bán.' },
        { label: 'Chuyên sâu Nam Hòa Xuân', href: '/nam-hoa-xuan', budget: 'Pillar', description: 'Phân tích nhà đất lẻ.' },
      ],
      relatedPaths: ['/khu-vuc', '/hoa-xuan', '/nam-hoa-xuan'],
      catalogHref: '/bat-dong-san?district=hoa-xuan',
    },
    {
      ...shared,
      id: 'khu-vuc-ngu-hanh-son',
      path: '/khu-vuc/da-nang/ngu-hanh-son',
      parentPath: '/khu-vuc',
      title: 'BĐS Ngũ Hành Sơn, Đà Nẵng',
      metaTitle: 'BĐS Ngũ Hành Sơn: đất nền, ven biển',
      metaDescription:
        'BĐS khu vực Ngũ Hành Sơn, Đà Nẵng: đất nền, nhà phố, ven biển. Giá tham chiếu và tin đang bán theo khu vực.',
      primaryKeyword: 'bất động sản ngũ hành sơn',
      eyebrow: 'Khu vực · Đà Nẵng',
      intro:
        'Ngũ Hành Sơn là cửa ngõ phía đông nam Đà Nẵng với đất nền Mai Đăng Chơn, Bá Tùng và khu ven biển Mỹ Khê.',
      sections: [
        {
          id: 'tong-quan',
          title: 'Tổng quan',
          paragraphs: [
            'Khu vực có nhiều loại hình từ đất nền, nhà phố đến sản phẩm du lịch. Giá thay đổi lớn theo khoảng cách tới biển.',
          ],
        },
      ],
      highlights: ['Đất nền', 'Ven biển', 'Mai Đăng Chơn', 'Du lịch'],
      faqs: [
        { question: 'Nên mua đất nền hay nhà phố Ngũ Hành Sơn?', answer: 'Tùy mục tiêu. Đất nền phù hợp tích sản; nhà phố phù hợp ở và kinh doanh. Cần kiểm tra pháp lý từng sản phẩm.' },
      ],
      priceBlock: {
        asOf: PRICE_AS_OF,
        source: PRICE_SOURCE,
        stats: [{ label: 'Đất nền', value: '25 – 45 triệu/m²' }, { label: 'Nhà phố', value: '6,0 – 15,0 tỷ' }],
      },
      map: { lat: 16.003, lng: 108.263, zoom: 13, label: 'Ngũ Hành Sơn, Đà Nẵng' },
      listingCriteria: { areas: ['ngu-hanh-son'], transaction: 'Bán' },
      ctas: [
        { label: 'Xem tin Ngũ Hành Sơn', href: '/bat-dong-san?district=ngu-hanh-son', budget: 'Mọi ngân sách', description: 'Danh sách đang bán.' },
        { label: 'Phân tích khu vực', href: '/ngu-hanh-son', budget: 'Pillar', description: 'Tổng quan và giá.' },
      ],
      relatedPaths: ['/khu-vuc', '/ngu-hanh-son', '/fpt-city-va-lang-dai-hoc'],
      catalogHref: '/bat-dong-san?district=ngu-hanh-son',
    },
    {
      ...shared,
      id: 'khu-vuc-son-tra',
      path: '/khu-vuc/da-nang/son-tra',
      parentPath: '/khu-vuc',
      title: 'BĐS Sơn Trà, Đà Nẵng',
      metaTitle: 'BĐS Sơn Trà: ven biển, nghỉ dưỡng',
      metaDescription:
        'BĐS khu vực Sơn Trà, Đà Nẵng: ven biển, nghỉ dưỡng, căn hộ và nhà phố. Giá tham chiếu và tin đang bán.',
      primaryKeyword: 'bất động sản sơn trà',
      eyebrow: 'Khu vực · Đà Nẵng',
      intro:
        'Sơn Trà là bán đảo ven biển phía đông bắc Đà Nẵng, nơi tập trung sản phẩm nghỉ dưỡng và căn hộ view biển.',
      sections: [
        {
          id: 'tong-quan',
          title: 'Tổng quan',
          paragraphs: [
            'Giá BĐS Sơn Trà phụ thuộc mạnh vào khoảng cách tới biển và view. Sản phẩm nghỉ dưỡng cần tính dòng tiền theo mùa.',
          ],
        },
      ],
      highlights: ['Ven biển', 'Nghỉ dưỡng', 'Căn hộ view biển'],
      faqs: [
        { question: 'Mua BĐS Sơn Trà để cho thuê có hiệu quả?', answer: 'Có thể, nhưng phụ thuộc mùa du lịch và mô hình vận hành. Nên tính dòng tiền ròng thận trọng.' },
      ],
      priceBlock: {
        asOf: PRICE_AS_OF,
        source: PRICE_SOURCE,
        stats: [{ label: 'Căn hộ view biển', value: '2,5 – 6,0 tỷ' }, { label: 'Nhà phố ven biển', value: '7,0 – 20,0 tỷ' }],
      },
      map: { lat: 16.106, lng: 108.252, zoom: 13, label: 'Sơn Trà, Đà Nẵng' },
      listingCriteria: { areas: ['son-tra'], transaction: 'Bán' },
      ctas: [
        { label: 'Xem tin Sơn Trà', href: '/bat-dong-san?district=son-tra', budget: 'Mọi ngân sách', description: 'Danh sách đang bán.' },
        { label: 'Tính lợi suất', href: '/tien-ich/loi-suat-cho-thue', budget: 'Công cụ', description: 'Ước tính dòng tiền.' },
      ],
      relatedPaths: ['/khu-vuc', '/ngu-hanh-son', '/tien-ich/loi-suat-cho-thue'],
      catalogHref: '/bat-dong-san?district=son-tra',
    },
    {
      ...shared,
      id: 'khu-vuc-hai-chau',
      path: '/khu-vuc/da-nang/hai-chau',
      parentPath: '/khu-vuc',
      title: 'BĐS Hải Châu, Đà Nẵng',
      metaTitle: 'BĐS Hải Châu: trung tâm, nhà phố, căn hộ',
      metaDescription:
        'BĐS khu vực Hải Châu, Đà Nẵng: nhà phố trung tâm, căn hộ, mặt bằng kinh doanh. Giá tham chiếu và tin đang bán.',
      primaryKeyword: 'bất động sản hải châu',
      eyebrow: 'Khu vực · Đà Nẵng',
      intro:
        'Hải Châu là quận trung tâm Đà Nẵng, tập trung nhà phố kinh doanh, căn hộ và mặt bằng cho thuê.',
      sections: [
        {
          id: 'tong-quan',
          title: 'Tổng quan',
          paragraphs: [
            'Giá BĐS Hải Châu cao hơn mặt bằng chung nhưng thanh khoản tốt nhờ vị trí trung tâm và nhu cầu thuê ổn định.',
          ],
        },
      ],
      highlights: ['Trung tâm', 'Nhà phố kinh doanh', 'Căn hộ', 'Thanh khoản'],
      faqs: [
        { question: 'Mua nhà phố Hải Châu để cho thuê có tốt?', answer: 'Có, nếu vị trí kinh doanh tốt. Cần tính giá mua cao và tỷ suất cho thuê tương ứng.' },
      ],
      priceBlock: {
        asOf: PRICE_AS_OF,
        source: PRICE_SOURCE,
        stats: [{ label: 'Nhà phố trung tâm', value: '8,0 – 30,0 tỷ' }, { label: 'Căn hộ', value: '2,5 – 6,0 tỷ' }],
      },
      map: { lat: 16.068, lng: 108.22, zoom: 13, label: 'Hải Châu, Đà Nẵng' },
      listingCriteria: { areas: ['hai-chau'], transaction: 'Bán' },
      ctas: [
        { label: 'Xem tin Hải Châu', href: '/bat-dong-san?district=hai-chau', budget: 'Mọi ngân sách', description: 'Danh sách đang bán.' },
        { label: 'Tính lợi suất', href: '/tien-ich/loi-suat-cho-thue', budget: 'Công cụ', description: 'Ước tính dòng tiền.' },
      ],
      relatedPaths: ['/khu-vuc', '/ngu-hanh-son', '/tien-ich/loi-suat-cho-thue'],
      catalogHref: '/bat-dong-san?district=hai-chau',
    },
    {
      ...shared,
      id: 'khu-vuc-dien-ban',
      path: '/khu-vuc/quang-nam/dien-ban',
      parentPath: '/khu-vuc',
      title: 'BĐS Điện Bàn, Quảng Nam',
      metaTitle: 'BĐS Điện Bàn, Quảng Nam: đất nền, ven sông',
      metaDescription:
        'BĐS khu vực Điện Bàn, Quảng Nam: đất nền, nhà phố, ven sông. Giá tham chiếu và tin đang bán cho nhà đầu tư mở rộng.',
      primaryKeyword: 'bất động sản điện bàn',
      eyebrow: 'Khu vực · Quảng Nam',
      intro:
        'Điện Bàn là cửa ngõ phía nam Đà Nẵng, thuộc Quảng Nam. Khu vực có đất nền và các dự án ven sông, phù hợp nhà đầu tư mở rộng danh mục.',
      sections: [
        {
          id: 'tong-quan',
          title: 'Tổng quan',
          paragraphs: [
            'Giá đất Điện Bàn thấp hơn Đà Nẵng nhưng phụ thuộc hạ tầng và tiến độ dự án. Cần kiểm tra pháp lý và quy hoạch kỹ hơn.',
          ],
        },
      ],
      highlights: ['Đất nền', 'Ven sông', 'Giá thấp hơn Đà Nẵng'],
      faqs: [
        { question: 'Có nên mua đất Điện Bàn để đầu tư?', answer: 'Có thể, nếu giá hợp lý và pháp lý rõ. Cần đánh giá hạ tầng và thanh khoản khu vực.' },
      ],
      priceBlock: {
        asOf: PRICE_AS_OF,
        source: PRICE_SOURCE,
        stats: [{ label: 'Đất nền', value: '12 – 25 triệu/m²' }],
      },
      map: { lat: 15.89, lng: 108.25, zoom: 12, label: 'Điện Bàn, Quảng Nam' },
      listingCriteria: { areas: ['dien-ban'], transaction: 'Bán' },
      ctas: [
        { label: 'Xem tin Điện Bàn', href: '/bat-dong-san?district=dien-ban', budget: 'Mọi ngân sách', description: 'Danh sách đang bán.' },
        { label: 'Checklist pháp lý', href: '/kien-thuc/phap-ly', budget: 'Bắt buộc', description: 'Kiểm tra trước khi mua.' },
      ],
      relatedPaths: ['/khu-vuc', '/kien-thuc/phap-ly', '/ngu-hanh-son'],
      catalogHref: '/bat-dong-san?district=dien-ban',
    },
  ];
}

function normalizePath(pathname: string): string {
  const clean = String(pathname || '/').split('?')[0].split('#')[0];
  if (clean === '/' || clean === '') return '/';
  return `/${clean.replace(/^\/+|\/+$/g, '')}`;
}

export const PILLAR_PAGE_BY_PATH: Record<string, PillarPageDef> = Object.fromEntries(
  PILLAR_PAGES.map(page => [normalizePath(page.path), page]),
);

export function listPillarPages(): readonly PillarPageDef[] {
  return PILLAR_PAGES;
}

export function getPillarPageByPath(pathname: string): PillarPageDef | undefined {
  return PILLAR_PAGE_BY_PATH[normalizePath(pathname)];
}

export function isPillarPage(pathname: string): boolean {
  return Boolean(getPillarPageByPath(pathname));
}

const ROAD_PREFIX = '/nam-hoa-xuan/duong/';

function slugify(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/gi, 'd')
    .replace(/[^a-z0-9]+/gi, '-')
    .replace(/^-+|-+$/g, '')
    .toLowerCase();
}

/** True for any pillar-managed path, including dynamic khu vực/road clusters. */
export function isPillarSeoPath(pathname: string): boolean {
  const path = normalizePath(pathname);
  if (PILLAR_PAGE_BY_PATH[path]) return true;
  if (path.startsWith('/khu-vuc/')) return true;
  if (path.startsWith(ROAD_PREFIX) && path.length > ROAD_PREFIX.length) return true;
  return false;
}

export function isPillarListingPath(pathname: string): boolean {
  const def = getPillarPageByPath(pathname);
  if (def) return Boolean(def.listingCriteria);
  const path = normalizePath(pathname);
  return path.startsWith('/khu-vuc/') || path.startsWith(ROAD_PREFIX);
}

const HIDDEN_STATUSES = new Set(['sold', 'hidden', 'deposited', 'expired']);

export function isPillarVisibleProperty(property: Property): boolean {
  if (HIDDEN_STATUSES.has(property.sale_status || 'available')) return false;
  return property.dedupe?.status !== 'duplicate';
}

function propertyHaystack(property: Property): string {
  return [
    property.title,
    property.location,
    property.project_name,
    property.type,
    property.street,
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();
}

export function propertyMatchesCriteria(
  property: Property,
  criteria: PillarListingCriteria,
): boolean {
  if (criteria.transaction) {
    const transaction = String(property.transaction_type || 'Bán');
    if (transaction !== criteria.transaction) return false;
  }
  if (criteria.areas?.length) {
    const area = classifyListingArea(property);
    if (!criteria.areas.includes(area)) return false;
  }
  if (criteria.types?.length) {
    if (!criteria.types.includes(property.type)) return false;
  }
  if (criteria.typeIncludes) {
    if (!String(property.type || '').toLowerCase().includes(criteria.typeIncludes.toLowerCase())) {
      return false;
    }
  }
  if (criteria.projectAny?.length) {
    const label = String(property.project_name || '').toLowerCase();
    if (!criteria.projectAny.some(item => label.includes(item.toLowerCase()))) return false;
  }
  if (criteria.keywordAny?.length) {
    const haystack = propertyHaystack(property);
    if (!criteria.keywordAny.some(item => haystack.includes(item.toLowerCase()))) return false;
  }
  if (criteria.priceRange) {
    const [min, max] = criteria.priceRange;
    const price = Number(property.price || 0);
    if (price < min || price > max) return false;
  }
  return true;
}

export function filterPillarProperties(
  properties: Property[],
  criteria?: PillarListingCriteria,
): Property[] {
  const visible = properties.filter(isPillarVisibleProperty);
  if (!criteria) return visible;
  return visible.filter(property => propertyMatchesCriteria(property, criteria));
}

const PROPERTY_LINK_KINDS: PillarPageDef['kind'][] = ['pillar', 'cluster', 'area', 'project', 'rental'];

/** Deepest pillar/cluster page a listing belongs to — used for tin → pillar backlinks. */
export function findPillarForProperty(property: Property): PillarPageDef | undefined {
  const matches = PILLAR_PAGES.filter(
    def => def.listingCriteria && PROPERTY_LINK_KINDS.includes(def.kind)
      && !def.path.startsWith('/khu-vuc')
      && propertyMatchesCriteria(property, def.listingCriteria),
  );
  if (!matches.length) return undefined;
  return matches.sort((a, b) => b.path.split('/').length - a.path.split('/').length)[0];
}

export interface PillarIndexability {
  indexable: boolean;
  availableCount: number;
  minListings: number;
  reason: 'ok' | 'inventory' | 'unique-content' | 'unknown';
}

export function evaluatePillarIndexability(
  pathname: string,
  properties: Property[],
): PillarIndexability {
  const path = normalizePath(pathname);
  const def = getPillarPageByPath(path);
  if (!def) {
    if (path.startsWith(ROAD_PREFIX)) {
      const cluster = getRoadClusterByPath(path, properties);
      const count = cluster?.listings.length ?? 0;
      const min = 3;
      return {
        indexable: count >= min,
        availableCount: count,
        minListings: min,
        reason: count >= min ? 'ok' : 'inventory',
      };
    }
    if (path.startsWith('/khu-vuc/')) {
      const defKv = getPillarPageByPath(path);
      if (!defKv) {
        return { indexable: false, availableCount: 0, minListings: 3, reason: 'unknown' };
      }
    }
    return { indexable: false, availableCount: 0, minListings: 3, reason: 'unknown' };
  }
  const available = filterPillarProperties(properties, def.listingCriteria);
  const min = def.minListingsForIndex;
  if (!def.uniqueContent) {
    return { indexable: false, availableCount: available.length, minListings: min, reason: 'unique-content' };
  }
  const indexable = available.length >= min;
  return {
    indexable,
    availableCount: available.length,
    minListings: min,
    reason: indexable ? 'ok' : 'inventory',
  };
}

export function getPillarBreadcrumbs(def: PillarPageDef): { name: string; path: string }[] {
  const crumbs: { name: string; path: string }[] = [{ name: 'Trang chủ', path: '/' }];
  const chain: PillarPageDef[] = [];
  let current: PillarPageDef | undefined = def;
  while (current) {
    chain.unshift(current);
    current = current.parentPath ? getPillarPageByPath(current.parentPath) : undefined;
  }
  chain.forEach((page, index) => {
    if (page.ancestors) {
      page.ancestors.forEach(ancestor => crumbs.push(ancestor));
    } else if (index < chain.length - 1 || page.path !== def.path) {
      if (!crumbs.some(crumb => crumb.path === page.path)) {
        crumbs.push({ name: page.title, path: page.path });
      }
    }
  });
  crumbs.push({ name: def.title, path: def.path });
  const seen = new Set<string>();
  return crumbs.filter(crumb => {
    if (seen.has(crumb.path)) return false;
    seen.add(crumb.path);
    return true;
  });
}

export function getPillarRelatedLinks(def: PillarPageDef): { name: string; path: string }[] {
  const links: { name: string; path: string }[] = [];
  const push = (name: string, path: string) => {
    if (path === def.path) return;
    if (links.some(link => link.path === path)) return;
    links.push({ name, path });
  };
  if (def.parentPath) {
    const parent = getPillarPageByPath(def.parentPath);
    if (parent) push(parent.title, parent.path);
  }
  PILLAR_PAGES.filter(page => page.parentPath === def.path).forEach(page =>
    push(page.title, page.path),
  );
  def.relatedPaths.forEach(path => {
    const page = getPillarPageByPath(path);
    if (page) push(page.title, page.path);
  });
  return links;
}

export interface RoadCluster {
  path: string;
  street: string;
  slug: string;
  listings: Property[];
  medianPrice: number;
  medianArea: number;
  pricePerM2: number;
  latestUpdate: string;
}

function median(values: number[]): number {
  if (!values.length) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0 ? (sorted[mid - 1] + sorted[mid]) / 2 : sorted[mid];
}

function propertyContentDate(property: Property): string {
  const raw = property.updated_at || property.created_at;
  if (!raw) return '';
  const date = new Date(raw);
  return Number.isNaN(date.getTime()) ? '' : date.toISOString().slice(0, 10);
}

/**
 * Road clusters exist only when the market actually has enough listings on the
 * same street. No static "every road" doorway pages.
 */
export function deriveRoadClusters(properties: Property[]): RoadCluster[] {
  const groups = new Map<string, Property[]>();
  filterPillarProperties(properties, { areas: ['nam-hoa-xuan'], transaction: 'Bán' }).forEach(property => {
    const street = String(property.street || '').trim();
    if (!street) return;
    const key = slugify(street);
    if (!key) return;
    const list = groups.get(key) || [];
    list.push(property);
    groups.set(key, list);
  });

  const clusters: RoadCluster[] = [];
  groups.forEach((listings, slug) => {
    if (listings.length < 3) return;
    const street = String(listings[0].street || '').trim();
    const prices = listings.map(item => Number(item.price || 0)).filter(Boolean);
    const areas = listings.map(item => Number(item.area || 0)).filter(Boolean);
    const totalPrice = prices.reduce((sum, value) => sum + value, 0);
    const totalArea = areas.reduce((sum, value) => sum + value, 0);
    const latestUpdate = listings.map(propertyContentDate).filter(Boolean).sort().pop() || '';
    clusters.push({
      path: `${ROAD_PREFIX}${slug}`,
      street,
      slug,
      listings,
      medianPrice: median(prices),
      medianArea: median(areas),
      pricePerM2: totalArea > 0 ? (totalPrice * 1_000_000_000) / totalArea / 1_000_000 : 0,
      latestUpdate,
    });
  });
  return clusters.sort((a, b) => b.listings.length - a.listings.length);
}

export function getRoadClusterByPath(pathname: string, properties: Property[]): RoadCluster | undefined {
  const path = normalizePath(pathname);
  if (!path.startsWith(ROAD_PREFIX)) return undefined;
  const slug = path.slice(ROAD_PREFIX.length);
  return deriveRoadClusters(properties).find(cluster => cluster.slug === slug);
}

/** Road cluster → a PillarPageDef-shaped template so the page renderer stays single-path. */
export function roadClusterToDef(cluster: RoadCluster): PillarPageDef {
  const priceText = cluster.medianPrice
    ? `${cluster.medianPrice.toFixed(1).replace('.', ',')} tỷ`
    : 'Đang cập nhật';
  return {
    id: `road-${cluster.slug}`,
    path: cluster.path,
    kind: 'cluster',
    parentPath: '/nam-hoa-xuan',
    title: `Nhà đất mặt tiền đường ${cluster.street}`,
    metaTitle: `Nhà đất đường ${cluster.street}, Nam Hòa Xuân`,
    metaDescription: `Nhà đất đang bán trên đường ${cluster.street}, Nam Hòa Xuân: ${cluster.listings.length} tin còn hàng, giá trung vị ${priceText}. Dữ liệu cập nhật từ tin đăng thật.`,
    primaryKeyword: `nhà đất đường ${cluster.street}`,
    eyebrow: 'Nam Hòa Xuân · Theo tuyến đường',
    intro: `Cụm tin nhà đất trên đường ${cluster.street} được tổng hợp tự động khi có ít nhất 3 tin còn hàng. Giá trung vị và diện tích bên dưới tính trực tiếp từ dữ liệu tin đăng, không phải giá chào chung của khu vực.`,
    sections: [
      {
        id: 'du-lieu',
        title: 'Dữ liệu đường này',
        paragraphs: [
          `Hiện có ${cluster.listings.length} tin còn hàng trên đường ${cluster.street}. Giá trung vị ${priceText}, diện tích trung vị ${Math.round(cluster.medianArea)}m².`,
          'Cụm đường chỉ được tạo khi đủ tin để tránh trang mỏng. Nếu số tin giảm dưới 3, trang chuyển noindex và không còn xuất hiện trong sitemap.',
        ],
      },
    ],
    highlights: [`${cluster.listings.length} tin còn hàng`, `Giá trung vị ${priceText}`, 'Dữ liệu tự động từ tin đăng'],
    faqs: [
      {
        question: `Giá nhà đất đường ${cluster.street} hiện nay?`,
        answer: `Giá trung vị từ ${cluster.listings.length} tin đang bán là ${priceText}. Giá thực tế phụ thuộc diện tích, chiều ngang và hướng.`,
      },
      {
        question: 'Vì sao chỉ một số đường có trang riêng?',
        answer: 'Trang cluster đường chỉ được tạo khi có ít nhất 3 tin còn hàng và dữ liệu độc nhất, nhằm tránh doorway page.',
      },
    ],
    priceBlock: {
      asOf: cluster.latestUpdate || PRICE_AS_OF,
      source: 'Tin đang bán trên House & Life',
      stats: [
        { label: 'Số tin còn hàng', value: String(cluster.listings.length) },
        { label: 'Giá trung vị', value: priceText },
        { label: 'Diện tích trung vị', value: `${Math.round(cluster.medianArea)} m²` },
        { label: 'Giá/m² trung bình', value: `${cluster.pricePerM2.toFixed(0)} triệu/m²` },
      ],
      note: 'Tính trực tiếp từ tin đang bán, cập nhật theo dữ liệu mới nhất.',
    },
    map: NAM_HOA_XUAN_MAP,
    listingCriteria: { areas: ['nam-hoa-xuan'], transaction: 'Bán' },
    ctas: [
      { label: 'Xem toàn bộ Nam Hòa Xuân', href: '/nam-hoa-xuan', budget: 'Pillar', description: 'Phân tích và quỹ hàng nhà đất lẻ.' },
      { label: 'Tính giá/m²', href: '/tien-ich/gia-m2', budget: 'Công cụ', description: 'So sánh lô cùng đường.' },
    ],
    relatedPaths: ['/nam-hoa-xuan', '/nam-hoa-xuan/dat-nen', '/nam-hoa-xuan/nha-pho'],
    catalogHref: '/bat-dong-san?district=nam-hoa-xuan',
    minListingsForIndex: 3,
    uniqueContent: true,
  };
}

/** Old valuable URLs → new pillar/cluster URLs (HTTP 301). */
export const PILLAR_REDIRECTS: Record<string, string> = {
  '/dat-nen-nam-hoa-xuan-da-nang': '/nam-hoa-xuan/dat-nen',
  '/dat-nen': '/nam-hoa-xuan/dat-nen',
  '/bat-dong-san/dat-nen': '/nam-hoa-xuan/dat-nen',
  '/nha-pho': '/nam-hoa-xuan/nha-pho',
  '/bat-dong-san/nha-pho': '/nam-hoa-xuan/nha-pho',
  '/bat-dong-san/hoa-xuan': '/hoa-xuan',
  '/dat-nen-nam-da-nang': '/nam-hoa-xuan/dat-nen',
  '/bat-dong-san/fpt-city': '/fpt-city-va-lang-dai-hoc',
  '/can-ho-da-nang-cho-thue': '/cho-thue',
  '/bat-dong-san/mai-dang-chon': '/ngu-hanh-son',
};

export function getPillarLastmod(pathname: string): string {
  const def = getPillarPageByPath(pathname);
  return def?.priceBlock?.asOf || '';
}

export function getPillarOverrideKey(pathname: string): string {
  return normalizePath(pathname);
}

/** Editorial overrides saved from the admin pillar editor. */
export interface PillarContentOverride {
  metaTitle?: string;
  metaDescription?: string;
  h1?: string;
  intro?: string;
  priceNote?: string;
  ctaLabel?: string;
  faqs?: PillarFaq[];
  updatedAt: string;
  updatedBy?: string;
}

export type PillarContentOverrideMap = Record<string, PillarContentOverride>;
