/**
 * Single source for /tien-ich tools: menu columns, SEO pillar pages, hub cards
 * and the client-side calculator dispatcher all read this catalog.
 */

export type ToolGroupId = 'tai-chinh' | 'phong-thuy' | 'lich-tu-vi' | 'sale';

export interface ToolFaq {
  question: string;
  answer: string;
}

export interface ToolSection {
  id: string;
  title: string;
  paragraphs: string[];
  bullets?: string[];
}

export interface ToolDef {
  /** Renderer id consumed by ToolCalculator. */
  id: string;
  /** Path segment under /tien-ich/. */
  slug: string;
  title: string;
  metaTitle: string;
  metaDescription: string;
  primaryKeyword: string;
  intro: string;
  highlights: string[];
  sections: ToolSection[];
  faqs: ToolFaq[];
  /** Inventory page the result should lead to. */
  searchHref: string;
  searchLabel: string;
  relatedPaths: string[];
}

export interface ToolGroup {
  id: ToolGroupId;
  title: string;
  description: string;
  tools: ToolDef[];
}

export const TOOL_BASE = '/tien-ich';

export const TOOL_DISCLAIMER =
  'Kết quả chỉ mang tính tham khảo, không thay thế báo giá chính thức từ ngân hàng, cơ quan thuế, đơn vị tư vấn hoặc chuyên gia phong thủy.';

export const OCCULT_DISCLAIMER =
  'Nội dung phong thủy và tử vi mang tính tham khảo, giải trí. Không cam kết tài lộc, sức khỏe hay kết quả giao dịch. Dữ liệu ngày sinh được xử lý ngay trên trình duyệt và không lưu lại.';

const financeSection = (formula: string): ToolSection[] => [
  {
    id: 'cong-thuc',
    title: 'Công thức và cách tính',
    paragraphs: [formula],
  },
  {
    id: 'dung-ket-qua',
    title: 'Dùng kết quả thế nào',
    paragraphs: [
      'Kết quả giúp bạn khoanh vùng ngân sách và so sánh phương án trước khi làm việc với ngân hàng hoặc chủ tài sản. Luôn đối chiếu với báo giá thực tế và điều kiện hợp đồng cụ thể.',
    ],
  },
];

function financeTool(input: {
  id: string;
  slug: string;
  title: string;
  metaTitle: string;
  metaDescription: string;
  primaryKeyword: string;
  intro: string;
  formula: string;
  highlights: string[];
  faqs: ToolFaq[];
  searchHref: string;
  searchLabel: string;
  relatedPaths: string[];
}): ToolDef {
  return {
    ...input,
    sections: financeSection(input.formula),
  };
}

const LOAN_RELATED = ['/tien-ich/lich-tra-no', '/tien-ich/kha-nang-vay', '/nam-hoa-xuan/nha-pho'];
const TAX_RELATED = ['/kien-thuc/phap-ly', '/nam-hoa-xuan/dat-nen', '/tien-ich/gia-m2'];

export const TOOL_GROUPS: ToolGroup[] = [
  {
    id: 'tai-chinh',
    title: 'Tính toán tài chính',
    description:
      'Tính lãi vay, thuế phí sang tên, giá/m², lợi suất cho thuê, chi phí xây nhà, khả năng vay và lịch trả nợ.',
    tools: [
      financeTool({
        id: 'loan',
        slug: 'tinh-lai-vay',
        title: 'Tính lãi vay mua nhà',
        metaTitle: 'Tính lãi vay mua nhà: trả góp hàng tháng 2026',
        metaDescription:
          'Công cụ tính lãi vay mua nhà theo dư nợ giảm dần và niên kim: nhập khoản vay, lãi suất, thời hạn để ước tính trả góp hàng tháng và tổng lãi.',
        primaryKeyword: 'tính lãi vay mua nhà',
        intro:
          'So sánh hai cách trả phổ biến: dư nợ giảm dần (gốc đều) và niên kim (trả đều mỗi tháng). Kết quả giúp ước tính dòng tiền trước khi quyết định vay.',
        formula:
          'Dư nợ giảm dần: gốc mỗi tháng = khoản vay / số tháng; lãi tháng = dư nợ đầu kỳ × lãi suất năm / 12. Niên kim: khoản trả cố định = P × r / (1 − (1 + r)^−n), trong đó P là khoản vay, r là lãi suất tháng, n là số tháng.',
        highlights: ['Dư nợ giảm dần', 'Niên kim', 'Tổng lãi', 'Trả tháng đầu'],
        faqs: [
          {
            question: 'Nên chọn dư nợ giảm dần hay niên kim?',
            answer:
              'Dư nợ giảm dần trả cao hơn lúc đầu nhưng tổng lãi thấp hơn. Niên kim dễ cân đối dòng tiền nhưng tổng lãi cao hơn nếu giữ hết thời hạn. Chọn theo thu nhập và kế hoạch trả trước hạn.',
          },
          {
            question: 'Lãi suất thả nổi được tính thế nào?',
            answer:
              'Công cụ dùng một mức lãi suất cố định cho toàn kỳ. Với lãi thả nổi, nên tính lại khi ngân hàng điều chỉnh và dự phòng mức tăng 1–2%/năm.',
          },
        ],
        searchHref: '/nam-hoa-xuan/nha-pho',
        searchLabel: 'Xem nhà phố phù hợp ngân sách',
        relatedPaths: LOAN_RELATED,
      }),
      financeTool({
        id: 'loan-schedule',
        slug: 'lich-tra-no',
        title: 'Lịch trả nợ vay mua nhà',
        metaTitle: 'Lịch trả nợ vay mua nhà: bảng gốc, lãi từng tháng',
        metaDescription:
          'Lập lịch trả nợ vay mua nhà theo dư nợ giảm dần: xem gốc, lãi, số tiền trả và dư nợ còn lại từng tháng để cân đối dòng tiền.',
        primaryKeyword: 'lịch trả nợ vay mua nhà',
        intro:
          'Bảng trả nợ từng tháng giúp bạn biết chính xác tháng nào cần bao nhiêu tiền, phần nào là gốc và phần nào là lãi.',
        formula:
          'Mỗi tháng: lãi = dư nợ đầu kỳ × lãi suất năm / 12; gốc = khoản vay / số tháng; dư nợ cuối kỳ = dư nợ đầu kỳ − gốc. Bảng hiển thị tối đa 24 tháng đầu để dễ theo dõi.',
        highlights: ['Bảng từng tháng', 'Gốc và lãi', 'Dư nợ còn lại', 'Xuất CSV'],
        faqs: [
          {
            question: 'Vì sao lãi giảm dần qua các tháng?',
            answer: 'Vì lãi tính trên dư nợ còn lại. Khi trả bớt gốc, dư nợ giảm nên tiền lãi tháng sau thấp hơn.',
          },
          {
            question: 'Có thể trả trước hạn không?',
            answer: 'Có. Kiểm tra điều khoản phạt trả trước hạn trong hợp đồng tín dụng; nhiều ngân hàng miễn phí sau 3–5 năm đầu.',
          },
        ],
        searchHref: '/tien-ich/tinh-lai-vay',
        searchLabel: 'Tính lại khoản vay',
        relatedPaths: ['/tien-ich/tinh-lai-vay', '/tien-ich/kha-nang-vay', '/nam-hoa-xuan/nha-pho'],
      }),
      financeTool({
        id: 'transfer-tax',
        slug: 'thue-phi-sang-ten',
        title: 'Tính thuế phí sang tên nhà đất',
        metaTitle: 'Thuế phí sang tên nhà đất 2026: lệ phí trước bạ, công chứng',
        metaDescription:
          'Ước tính thuế phí sang tên nhà đất: lệ phí trước bạ 0,5%, phí công chứng và thuế thu nhập cá nhân 2% của bên bán, kèm nguồn và ngày cập nhật.',
        primaryKeyword: 'thuế phí sang tên nhà đất',
        intro:
          'Tách rõ chi phí bên mua và bên bán để tránh nhầm lẫn khi thỏa thuận. Số liệu dựa trên mức phổ biến đang áp dụng, có ghi nguồn tham chiếu.',
        formula:
          'Lệ phí trước bạ = giá chuyển nhượng × 0,5% (bên mua). Phí công chứng tham khảo ~0,1%, tối thiểu 100.000 đ. Thuế TNCN = giá chuyển nhượng × 2% (bên bán). Giá tính thuế có thể khác giá hợp đồng theo bảng giá đất địa phương.',
        highlights: ['Bên mua/bên bán', 'Lệ phí trước bạ', 'Công chứng', 'Nguồn tham chiếu'],
        faqs: [
          {
            question: 'Ai chịu thuế khi mua bán?',
            answer:
              'Thông thường bên bán chịu thuế TNCN 2%, bên mua chịu lệ phí trước bạ 0,5% và phí công chứng. Hai bên có thể thỏa thuận khác nhưng phải ghi rõ trong hợp đồng.',
          },
          {
            question: 'Giá tính thuế là giá nào?',
            answer:
              'Cơ quan thuế có thể tính theo giá hợp đồng hoặc bảng giá đất do UBND tỉnh ban hành, tùy mức nào cao hơn. Nên hỏi chi cục thuế nơi có tài sản để có số chính xác.',
          },
          {
            question: 'Ngày cập nhật của công cụ?',
            answer: 'Mức phí tham chiếu cập nhật tháng 12/2026. Chính sách có thể thay đổi; luôn kiểm tra văn bản mới nhất trước khi giao dịch.',
          },
        ],
        searchHref: '/nam-hoa-xuan/dat-nen',
        searchLabel: 'Xem đất nền đang bán',
        relatedPaths: TAX_RELATED,
      }),
      financeTool({
        id: 'price-per-m2',
        slug: 'gia-m2',
        title: 'Tính giá mỗi m² nhà đất',
        metaTitle: 'Tính giá/m² nhà đất: so sánh nhanh hai tài sản',
        metaDescription:
          'Quy đổi giá bán ra giá/m² và so sánh hai tài sản cùng khu vực. Công cụ giúp nhận diện sản phẩm đắt hoặc rẻ so với mặt bằng.',
        primaryKeyword: 'tính giá m2 nhà đất',
        intro:
          'Giá/m² là thước đo trung tính nhất khi so sánh đất nền, nhà phố và căn hộ. Nhập giá và diện tích của hai tài sản để thấy chênh lệch.',
        formula: 'Giá/m² = tổng giá (tỷ) × 1.000.000.000 / diện tích (m²). So sánh bằng tỷ lệ chênh lệch giữa hai kết quả.',
        highlights: ['Quy đổi giá/m²', 'So sánh 2 tài sản', 'Đất nền & căn hộ', 'Định dạng VNĐ'],
        faqs: [
          {
            question: 'Giá/m² có đủ để kết luận đắt rẻ?',
            answer:
              'Không. Cần cùng loại hình, cùng khu vực, cùng loại đường và điều chỉnh theo hướng, pháp lý, chiều ngang. Giá/m² chỉ là bước đầu.',
          },
          {
            question: 'Căn hộ có tính giá/m² theo diện tích tim tường không?',
            answer:
              'Thị trường thường dùng diện tích thông thủy hoặc tim tường tùy chủ đầu tư. Khi so sánh, phải dùng cùng cách tính.',
          },
        ],
        searchHref: '/nam-hoa-xuan/gia-dat',
        searchLabel: 'Xem bảng giá đất Nam Hòa Xuân',
        relatedPaths: ['/nam-hoa-xuan/gia-dat', '/kien-thuc/gia-thi-truong', '/can-ho-hoa-xuan/so-sanh'],
      }),
      financeTool({
        id: 'rental-yield',
        slug: 'loi-suat-cho-thue',
        title: 'Tính lợi suất cho thuê',
        metaTitle: 'Tính lợi suất cho thuê: yield gộp và ròng',
        metaDescription:
          'Tính lợi suất cho thuê gộp và ròng từ giá mua, tiền thuê, chi phí vận hành và tỷ lệ trống. Công cụ cho nhà đầu tư dòng tiền.',
        primaryKeyword: 'tính lợi suất cho thuê',
        intro:
          'Yield gộp cho biết tiền thuê so với giá mua; yield ròng trừ chi phí vận hành và tỷ lệ trống. Cả hai đều cần thiết để đánh giá dòng tiền thực.',
        formula:
          'Yield gộp = tiền thuê 12 tháng / giá mua. Yield ròng = (tiền thuê − chi phí vận hành) × 12 × (1 − tỷ lệ trống) / giá mua.',
        highlights: ['Yield gộp', 'Yield ròng', 'Chi phí vận hành', 'Tỷ lệ trống'],
        faqs: [
          {
            question: 'Yield bao nhiêu là tốt?',
            answer:
              'Tùy khu vực và loại hình. Căn hộ Đà Nẵng thường 4–6%/năm gộp; nhà phố cho thuê có thể cao hơn nhưng rủi ro trống và chi phí sửa chữa lớn hơn. So sánh với lãi tiết kiệm và rủi ro.',
          },
          {
            question: 'Có tính tăng giá tài sản vào yield không?',
            answer: 'Không. Yield chỉ phản ánh dòng tiền cho thuê. Tăng giá là kỳ vọng riêng, không nên gộp vào lợi suất cho thuê.',
          },
        ],
        searchHref: '/cho-thue',
        searchLabel: 'Xem tin cho thuê',
        relatedPaths: ['/cho-thue', '/kien-thuc/kinh-nghiem-mua-ban', '/can-ho-hoa-xuan'],
      }),
      financeTool({
        id: 'construction-cost',
        slug: 'chi-phi-xay-nha',
        title: 'Tính chi phí xây nhà',
        metaTitle: 'Tính chi phí xây nhà theo diện tích và đơn giá',
        metaDescription:
          'Ước tính chi phí xây nhà từ diện tích đất, số tầng, đơn giá/m², hệ số móng và mái. Kết quả tham khảo để lập ngân sách xây dựng.',
        primaryKeyword: 'tính chi phí xây nhà',
        intro:
          'Chi phí xây dựng phụ thuộc diện tích sàn, móng, mái và đơn giá hoàn thiện. Công cụ giúp ước tính tổng ngân sách trước khi làm việc với nhà thầu.',
        formula:
          'Diện tích sàn = diện tích đất × số tầng. Diện tích móng = đất × 30%; mái = đất × 50%. Tổng diện tích tính phí = sàn + móng + mái. Chi phí = tổng diện tích × đơn giá/m².',
        highlights: ['Diện tích sàn', 'Hệ số móng/mái', 'Đơn giá/m²', 'Tổng ngân sách'],
        faqs: [
          {
            question: 'Đơn giá xây nhà hiện nay bao nhiêu?',
            answer:
              'Tham khảo 5–7 triệu/m² cho xây thô và 7–12 triệu/m² cho hoàn thiện tùy vật liệu, thiết kế và địa điểm. Luôn lấy báo giá chi tiết từ nhà thầu.',
          },
          {
            question: 'Hệ số móng và mái có cố định không?',
            answer:
              'Không. Móng băng, móng cọc, mái bằng hoặc mái ngói có hệ số khác nhau. Công cụ dùng mức phổ biến để ước tính nhanh; cần điều chỉnh theo thiết kế thực tế.',
          },
        ],
        searchHref: '/nam-hoa-xuan/dat-nen',
        searchLabel: 'Xem đất nền để xây nhà',
        relatedPaths: ['/nam-hoa-xuan/dat-nen', '/kien-thuc/ha-tang', '/tien-ich/kha-nang-vay'],
      }),
      financeTool({
        id: 'affordability',
        slug: 'kha-nang-vay',
        title: 'Tính khả năng vay mua nhà',
        metaTitle: 'Tính khả năng vay mua nhà theo thu nhập',
        metaDescription:
          'Ước tính khoản vay tối đa theo thu nhập, nợ hiện có, vốn tự có, lãi suất và thời hạn. Giúp khoanh vùng ngân sách mua nhà phù hợp.',
        primaryKeyword: 'tính khả năng vay mua nhà',
        intro:
          'Ngân hàng thường giới hạn tổng trả nợ ở khoảng 50% thu nhập khả dụng. Công cụ ước tính khoản vay tối đa và giá trị nhà có thể mua.',
        formula:
          'Ngân sách trả hàng tháng = (thu nhập − nợ hiện có) × tỷ lệ DTI. Khoản vay tối đa theo niên kim = ngân sách × (1 − (1 + r)^−n) / r. Giá nhà tối đa = khoản vay + vốn tự có.',
        highlights: ['Thu nhập & nợ', 'Tỷ lệ DTI', 'Khoản vay tối đa', 'Vốn tự có'],
        faqs: [
          {
            question: 'Ngân hàng cho vay tối đa bao nhiêu?',
            answer:
              'Thường 70–80% giá trị tài sản với khách hàng có thu nhập chứng minh. Mức cụ thể phụ thuộc hồ sơ, lịch sử tín dụng và chính sách từng ngân hàng.',
          },
          {
            question: 'Tỷ lệ DTI 50% có an toàn?',
            answer:
              '50% là mức tối đa nhiều ngân hàng xét. Để an toàn, nên giữ tổng trả nợ dưới 40% thu nhập và dự phòng 6–12 tháng chi phí sinh hoạt.',
          },
        ],
        searchHref: '/nam-hoa-xuan/nha-pho',
        searchLabel: 'Xem nhà phố trong ngân sách',
        relatedPaths: ['/tien-ich/tinh-lai-vay', '/nam-hoa-xuan/nha-pho', '/kien-thuc/phap-ly'],
      }),
      financeTool({
        id: 'commission',
        slug: 'hoa-hong-sale',
        title: 'Tính hoa hồng và chi phí đăng tin',
        metaTitle: 'Tính hoa hồng sale BĐS và chi phí đăng tin',
        metaDescription:
          'Tính hoa hồng môi giới theo giá bán, thưởng nóng và trừ chi phí quảng cáo, đăng tin. Công cụ cho sale cân đối thu nhập thực nhận.',
        primaryKeyword: 'tính hoa hồng sale bất động sản',
        intro:
          'Thu nhập thực nhận không chỉ là tỷ lệ hoa hồng. Trừ thêm chi phí quảng cáo, đăng tin và thưởng nóng để biết con số cuối cùng.',
        formula:
          'Hoa hồng = giá bán × tỷ lệ + thưởng nóng. Thu nhập ròng = hoa hồng − chi phí đăng tin − chi phí khác.',
        highlights: ['Tỷ lệ hoa hồng', 'Thưởng nóng', 'Chi phí đăng tin', 'Thu nhập ròng'],
        faqs: [
          {
            question: 'Tỷ lệ hoa hồng môi giới phổ biến?',
            answer:
              'Nhà đất lẻ thường 1–2% mỗi bên; dự án có thể 2–3% tùy chủ đầu tư và chính sách. Luôn xác nhận bằng hợp đồng cộng tác.',
          },
          {
            question: 'Chi phí đăng tin có được trừ?',
            answer:
              'Công cụ cho phép nhập chi phí đăng tin và quảng cáo để tính thu nhập ròng. Đây là khoản sale thường tự chi trả khi chạy tin.',
          },
        ],
        searchHref: '/my/properties',
        searchLabel: 'Vào quản lý tin đăng',
        relatedPaths: ['/my/properties', '/moi-gioi', '/lien-he'],
      }),
    ],
  },
  {
    id: 'phong-thuy',
    title: 'Phong thủy nhà ở',
    description:
      'Hướng nhà theo tuổi/Bát trạch, mệnh ngũ hành, tuổi mua nhà, la bàn, thước Lỗ Ban và bố trí không gian tham khảo.',
    tools: [
      {
        id: 'house-direction',
        slug: 'huong-nha-theo-tuoi',
        title: 'Hướng nhà theo tuổi (Bát trạch)',
        metaTitle: 'Hướng nhà theo tuổi: Bát trạch tham khảo 2026',
        metaDescription:
          'Tính cung mệnh và 8 hướng Bát trạch theo năm sinh, giới tính. Kết quả tham khảo để chọn hướng nhà, không cam kết tài lộc hay sức khỏe.',
        primaryKeyword: 'hướng nhà theo tuổi',
        intro:
          'Bát trạch chia 8 cung mệnh với 4 hướng tốt và 4 hướng cần thận trọng. Công cụ tính nhanh theo năm sinh và giới tính; kết quả chỉ để tham khảo.',
        highlights: ['Cung mệnh', 'Đông/Tây tứ mệnh', '4 hướng tốt', 'Tham khảo'],
        sections: [
          {
            id: 'cach-tinh',
            title: 'Cách tính cung mệnh',
            paragraphs: [
              'Cộng các chữ số năm sinh đến khi còn một chữ số. Nam lấy 11 trừ tổng (nếu ra 5 quy về 2); nữ lấy 4 cộng tổng (nếu ra 5 quy về 8). Kết quả 1–9 tương ứng 8 cung Khảm, Khôn, Chấn, Tốn, Càn, Đoài, Cấn, Ly.',
            ],
          },
          {
            id: 'dung-the-nao',
            title: 'Dùng kết quả thế nào',
            paragraphs: [
              'Chọn hướng cửa chính hoặc hướng ban thờ theo nhóm hướng tốt nếu điều kiện thực tế cho phép. Ánh sáng, thông gió, pháp lý và công năng vẫn là yếu tố quyết định.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Hướng nhà theo tuổi có chính xác tuyệt đối?',
            answer: 'Không. Đây là hệ tham khảo. Nên cân bằng với vị trí, ánh sáng, thông gió và công năng sử dụng.',
          },
          {
            question: 'Vợ chồng khác tuổi thì chọn hướng theo ai?',
            answer:
              'Nhiều gia đình ưu tiên người trụ cột hoặc người trực tiếp sử dụng nhà. Có thể dùng công cụ xem tuổi vợ chồng để tham khảo thêm.',
          },
        ],
        searchHref: '/nam-hoa-xuan/nha-pho',
        searchLabel: 'Xem nhà phố theo hướng thực tế',
        relatedPaths: ['/kien-thuc/phong-thuy', '/tien-ich/cung-menh', '/tien-ich/xem-tuoi-vo-chong', '/nam-hoa-xuan/nha-pho'],
      },
      {
        id: 'menh-ngu-hanh',
        slug: 'menh-ngu-hanh',
        title: 'Mệnh ngũ hành theo năm sinh',
        metaTitle: 'Mệnh ngũ hành theo năm sinh: nạp âm, can chi',
        metaDescription:
          'Tra can chi và mệnh nạp âm theo năm sinh: Kim, Mộc, Thủy, Hỏa, Thổ. Nội dung tham khảo về màu sắc, vật liệu và hướng hỗ trợ.',
        primaryKeyword: 'mệnh ngũ hành theo năm sinh',
        intro:
          'Mỗi năm sinh có can chi và nạp âm tương ứng một hành. Công cụ tra nhanh để tham khảo khi chọn màu sắc, vật liệu hoặc hướng không gian.',
        highlights: ['Can chi', 'Nạp âm', 'Ngũ hành', 'Tham khảo'],
        sections: [
          {
            id: 'nap-am',
            title: 'Nạp âm là gì',
            paragraphs: [
              'Nạp âm là tên gọi kết hợp can chi theo chu kỳ 60 năm, mỗi cặp can chi gắn với một hành. Ví dụ Giáp Thìn thuộc Phúc Đăng Hỏa. Đây là hệ tham khảo văn hóa, không phải chỉ số khoa học.',
            ],
          },
          {
            id: 'ung-dung',
            title: 'Ứng dụng tham khảo',
            paragraphs: [
              'Có thể dùng để chọn tông màu, vật liệu gỗ/đá/kim loại hoặc hướng bố trí theo sở thích. Không nên đánh đổi công năng và an toàn để chạy theo một hành.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Mệnh nạp âm có dùng để chọn hướng nhà không?',
            answer: 'Có thể tham khảo, nhưng hướng nhà theo Bát trạch dùng cung mệnh. Hai hệ khác nhau; không nên trộn lẫn để kết luận cứng.',
          },
          {
            question: 'Sinh trước Tết âm lịch tính năm nào?',
            answer: 'Theo truyền thống, tính theo năm âm lịch. Nếu sinh trước Tết, nên dùng năm âm lịch trước để tra can chi.',
          },
        ],
        searchHref: '/kien-thuc/phong-thuy',
        searchLabel: 'Đọc thêm về phong thủy',
        relatedPaths: ['/tien-ich/huong-nha-theo-tuoi', '/tien-ich/cung-menh', '/kien-thuc/phong-thuy'],
      },
      {
        id: 'tuoi-mua-nha',
        slug: 'tuoi-mua-nha',
        title: 'Xem tuổi mua nhà, xây nhà',
        metaTitle: 'Xem tuổi mua nhà, xây nhà: Kim Lâu, Hoang Ốc, Tam Tai',
        metaDescription:
          'Kiểm tra tuổi theo Kim Lâu, Hoang Ốc, Tam Tai cho năm dự định mua hoặc xây nhà. Kết quả tham khảo, không thay thế tư vấn chuyên môn.',
        primaryKeyword: 'xem tuổi mua nhà',
        intro:
          'Ba hệ kiểm tra phổ biến khi chọn năm xây nhà: Kim Lâu, Hoang Ốc và Tam Tai. Công cụ tính nhanh theo năm sinh và năm dự định.',
        highlights: ['Kim Lâu', 'Hoang Ốc', 'Tam Tai', 'Năm dự định'],
        sections: [
          {
            id: 'ba-he',
            title: 'Ba hệ kiểm tra',
            paragraphs: [
              'Kim Lâu xét tuổi mụ chia 9 dư 1, 3, 6, 8. Hoang Ốc xét tuổi mụ chia 6, tốt ở Nhất Cát, Nhì Nghi, Tứ Tấn Tài. Tam Tai xét nhóm tuổi gặp năm hạn theo con giáp.',
            ],
          },
          {
            id: 'luu-y',
            title: 'Lưu ý khi dùng',
            paragraphs: [
              'Đây là quan niệm dân gian tham khảo. Nếu năm chưa đẹp nhưng vị trí và tài chính tốt, nhiều gia đình vẫn tiến hành và chọn ngày giờ phù hợp. Không nên trì hoãn cơ hội tốt chỉ vì một hệ kiểm tra.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Tuổi mụ tính thế nào?',
            answer: 'Tuổi mụ = năm dự định − năm sinh + 1. Công cụ dùng tuổi mụ để tính Kim Lâu và Hoang Ốc.',
          },
          {
            question: 'Có phải cứ phạm Kim Lâu là không được xây?',
            answer: 'Không. Đây là tham khảo. Nhiều người vẫn xây và chọn ngày, giờ, hướng theo tư vấn riêng. Quyết định nên dựa trên pháp lý, tài chính và thiết kế.',
          },
        ],
        searchHref: '/nam-hoa-xuan/dat-nen',
        searchLabel: 'Xem đất nền để xây nhà',
        relatedPaths: ['/tien-ich/ngay-tot', '/tien-ich/cung-menh', '/nam-hoa-xuan/dat-nen'],
      },
      {
        id: 'compass',
        slug: 'la-ban-huong-nha',
        title: 'La bàn hướng nhà',
        metaTitle: 'La bàn hướng nhà online: đổi độ sang 8 hướng',
        metaDescription:
          'Nhập số độ la bàn để đổi sang 8 hướng Bắc, Đông Bắc, Đông, Đông Nam, Nam, Tây Nam, Tây, Tây Bắc. Dùng tham khảo khi xem hướng nhà.',
        primaryKeyword: 'la bàn hướng nhà',
        intro:
          'Nhập góc đo từ la bàn điện thoại hoặc la bàn cầm tay để biết hướng tương ứng. Công cụ chỉ đổi đơn vị, không thay la bàn hiệu chuẩn.',
        highlights: ['0–360°', '8 hướng', 'Đổi nhanh', 'Tham khảo'],
        sections: [
          {
            id: 'cach-do',
            title: 'Cách đo hướng nhà',
            paragraphs: [
              'Đứng ở giữa cửa chính, hướng ra ngoài, giữ điện thoại tránh xa kim loại và nam châm. Đọc độ ổn định rồi nhập vào công cụ. Sai số 5–10° là bình thường với la bàn điện thoại.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Hướng nhà tính theo cửa chính hay ban công?',
            answer: 'Phổ biến là hướng cửa chính với nhà phố, hướng ban công với căn hộ. Cần thống nhất cách tính khi so sánh.',
          },
          {
            question: 'La bàn điện thoại có chính xác?',
            answer: 'Đủ để tham khảo nhưng có thể lệch do từ trường. Với giao dịch quan trọng, nên dùng la bàn cầm tay đã hiệu chuẩn.',
          },
        ],
        searchHref: '/nam-hoa-xuan/nha-pho',
        searchLabel: 'Xem nhà phố theo hướng',
        relatedPaths: ['/tien-ich/huong-nha-theo-tuoi', '/kien-thuc/phong-thuy', '/nam-hoa-xuan/nha-pho'],
      },
      {
        id: 'lo-ban',
        slug: 'thuoc-lo-ban',
        title: 'Thước Lỗ Ban',
        metaTitle: 'Thước Lỗ Ban online: đo cửa, bàn thờ, nội thất',
        metaDescription:
          'Nhập kích thước cm để tra cung Tài, Bệnh, Ly, Nghĩa, Quan, Kiếp, Hại, Bản theo thước Lỗ Ban 42,9 cm, 38,8 cm và 52,2 cm.',
        primaryKeyword: 'thước lỗ ban',
        intro:
          'Thước Lỗ Ban chia chu kỳ thành 8 cung, trong đó 4 cung tốt. Công cụ giúp tra nhanh kích thước cửa, bàn thờ hoặc nội thất theo hệ thước phổ biến.',
        highlights: ['42,9 cm', '38,8 cm', '52,2 cm', '8 cung'],
        sections: [
          {
            id: 'cach-dung',
            title: 'Chọn hệ thước nào',
            paragraphs: [
              '42,9 cm dùng cho thông thủy cửa và nội thất dương trạch; 38,8 cm thường dùng cho âm phần; 52,2 cm dùng cho dương trạch theo một số trường phái. Kích thước thực tế còn phụ thuộc kết cấu và công năng.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Kích thước Lỗ Ban có bắt buộc?',
            answer: 'Không bắt buộc. Đây là tham khảo văn hóa. Cần ưu tiên an toàn, ánh sáng, thông gió và công năng sử dụng.',
          },
          {
            question: 'Đo thông thủy là đo gì?',
            answer: 'Là khoảng lọt lòng của cửa hoặc ô chờ, không tính khuôn. Cần đo đúng để tra cung chính xác.',
          },
        ],
        searchHref: '/nam-hoa-xuan/nha-pho',
        searchLabel: 'Xem nhà phố đang bán',
        relatedPaths: ['/tien-ich/bo-tri-nha', '/kien-thuc/phong-thuy', '/nam-hoa-xuan/nha-pho'],
      },
      {
        id: 'bo-tri-nha',
        slug: 'bo-tri-nha',
        title: 'Bố trí cửa, bếp, phòng ngủ (tham khảo)',
        metaTitle: 'Bố trí cửa, bếp, phòng ngủ theo Bát trạch (tham khảo)',
        metaDescription:
          'Gợi ý bố trí cửa chính, bếp và phòng ngủ theo cung mệnh Bát trạch. Nội dung tham khảo, ưu tiên công năng, ánh sáng và an toàn.',
        primaryKeyword: 'bố trí nhà theo phong thủy',
        intro:
          'Công cụ gợi ý vị trí tương đối của cửa, bếp và phòng ngủ theo 4 hướng tốt của cung mệnh. Đây là gợi ý tham khảo, không thay thiết kế kiến trúc.',
        highlights: ['Cửa chính', 'Bếp', 'Phòng ngủ', 'Bát trạch'],
        sections: [
          {
            id: 'nguyen-tac',
            title: 'Nguyên tắc tham khảo',
            paragraphs: [
              'Cửa chính nên đón hướng tốt và ánh sáng. Bếp đặt ở vị trí kín, thoáng, tránh đối diện trực tiếp cửa chính. Phòng ngủ ưu tiên yên tĩnh, thoáng khí; hướng tốt chỉ là yếu tố cộng thêm.',
            ],
          },
          {
            id: 'uu-tien',
            title: 'Ưu tiên thực tế',
            paragraphs: [
              'Không nên hy sinh lối đi, phòng cháy, thoát nước hoặc ánh sáng để chạy theo hướng. Nếu cấu trúc cố định, có thể điều chỉnh bằng nội thất và bố trí cửa phụ.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Bếp nhìn ra cửa chính có sao không?',
            answer: 'Theo quan niệm tham khảo, bếp đối diện trực tiếp cửa chính không được ưa chuộng. Có thể dùng vách ngăn hoặc đảo bếp để giảm tầm nhìn trực diện.',
          },
          {
            question: 'Kết quả có thay thế tư vấn kiến trúc?',
            answer: 'Không. Đây chỉ là gợi ý tham khảo. Thiết kế cần tuân thủ quy chuẩn xây dựng và nhu cầu sử dụng thực tế.',
          },
        ],
        searchHref: '/nam-hoa-xuan/nha-pho',
        searchLabel: 'Xem nhà phố theo bố trí thực tế',
        relatedPaths: ['/tien-ich/huong-nha-theo-tuoi', '/tien-ich/thuoc-lo-ban', '/kien-thuc/phong-thuy'],
      },
    ],
  },
  {
    id: 'lich-tu-vi',
    title: 'Lịch và tử vi',
    description:
      'Lịch âm dương, ngày tốt động thổ/nhập trạch/ký hợp đồng, giờ hoàng đạo, xem tuổi vợ chồng, cung mệnh, sao hạn và lá số cơ bản.',
    tools: [
      {
        id: 'lunar-date',
        slug: 'lich-am-duong',
        title: 'Lịch âm dương',
        metaTitle: 'Đổi lịch âm dương online 2026',
        metaDescription:
          'Đổi ngày dương sang âm và ngày âm sang dương, kèm can chi ngày. Tiện tra ngày cúng, động thổ hoặc ký hợp đồng.',
        primaryKeyword: 'lịch âm dương',
        intro:
          'Nhập ngày dương để xem ngày âm tương ứng hoặc ngược lại. Công cụ dùng lịch âm Việt Nam theo múi giờ Asia/Ho_Chi_Minh.',
        highlights: ['Dương → âm', 'Âm → dương', 'Can chi ngày', 'Tháng nhuận'],
        sections: [
          {
            id: 'luu-y',
            title: 'Lưu ý về tháng nhuận',
            paragraphs: [
              'Khi đổi từ âm sang dương, công cụ trả về tháng thường nếu năm có tháng nhuận. Với ngày trong tháng nhuận, nên đối chiếu lịch chính thức hoặc dùng ngày dương đã biết.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Lịch âm dùng múi giờ nào?',
            answer: 'Công cụ dùng múi giờ Việt Nam (UTC+7). Ngày lễ Tết có thể chênh 1 ngày so với lịch Trung Quốc.',
          },
          {
            question: 'Có xem được ngày tốt xấu không?',
            answer: 'Trang này chỉ đổi ngày. Dùng công cụ Ngày tốt để xem trực ngày và gợi ý việc nên làm.',
          },
        ],
        searchHref: '/tien-ich/ngay-tot',
        searchLabel: 'Xem ngày tốt',
        relatedPaths: ['/tien-ich/ngay-tot', '/tien-ich/gio-hoang-dao', '/tien-ich/tuoi-mua-nha'],
      },
      {
        id: 'good-days',
        slug: 'ngay-tot',
        title: 'Ngày tốt động thổ, nhập trạch, ký hợp đồng',
        metaTitle: 'Xem ngày tốt động thổ, nhập trạch, ký hợp đồng 2026',
        metaDescription:
          'Tra ngày tốt theo trực ngày cho động thổ, nhập trạch, ký hợp đồng và cưới hỏi. Kết quả tham khảo, kèm can chi và lưu ý.',
        primaryKeyword: 'xem ngày tốt',
        intro:
          'Chọn ngày theo trực ngày (12 trực) là cách phổ biến. Công cụ tính can chi, trực ngày và gợi ý nhóm việc phù hợp cho từng ngày.',
        highlights: ['12 trực', 'Động thổ', 'Nhập trạch', 'Ký hợp đồng'],
        sections: [
          {
            id: 'cach-xem',
            title: 'Cách xem trực ngày',
            paragraphs: [
              'Trực ngày được tính từ chi của ngày và tháng âm lịch. Các trực Trừ, Bình, Định, Thành, Khai thường được chọn cho việc lớn; Trực Phá, Nguy, Bế cần thận trọng. Công cụ chỉ là gợi ý tham khảo.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Ngày tốt có thay thế pháp lý không?',
            answer: 'Không. Ngày ký hợp đồng cần đảm bảo các bên có mặt, hồ sơ hợp lệ và điều khoản rõ ràng. Yếu tố ngày chỉ là tham khảo.',
          },
          {
            question: 'Có cần xem thêm giờ không?',
            answer: 'Nhiều gia đình xem thêm giờ hoàng đạo. Dùng công cụ Giờ hoàng đạo sau khi chọn ngày.',
          },
        ],
        searchHref: '/nam-hoa-xuan/dat-nen',
        searchLabel: 'Xem đất nền để động thổ',
        relatedPaths: ['/tien-ich/gio-hoang-dao', '/tien-ich/lich-am-duong', '/nam-hoa-xuan/dat-nen'],
      },
      {
        id: 'auspicious-hours',
        slug: 'gio-hoang-dao',
        title: 'Giờ hoàng đạo theo ngày',
        metaTitle: 'Giờ hoàng đạo hôm nay: 6 khung giờ tốt',
        metaDescription:
          'Tra 6 giờ hoàng đạo theo can chi ngày: Thanh Long, Minh Đường, Kim Quỹ, Thiên Đức, Ngọc Đường, Tư Mệnh.',
        primaryKeyword: 'giờ hoàng đạo',
        intro:
          'Mỗi ngày có 6 khung giờ hoàng đạo xen kẽ 6 giờ hắc đạo. Công cụ tính theo chi ngày để bạn chọn giờ ký hợp đồng hoặc khởi công.',
        highlights: ['6 khung giờ', 'Thanh Long', 'Ngọc Đường', 'Theo ngày'],
        sections: [
          {
            id: 'cach-tinh',
            title: 'Cách tính giờ hoàng đạo',
            paragraphs: [
              'Giờ hoàng đạo khởi từ vị trí Thanh Long theo chi ngày, sau đó cộng các khoảng 0, 1, 4, 5, 7, 10 để ra 6 khung giờ tốt. Công cụ áp dụng bảng nhất quán với lịch phổ biến.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Giờ hoàng đạo có cố định hàng ngày?',
            answer: 'Không. Giờ hoàng đạo thay đổi theo chi của ngày, nên mỗi ngày có 6 khung giờ khác nhau.',
          },
          {
            question: 'Có nên dời lịch vì giờ xấu?',
            answer: 'Chỉ nên tham khảo. Ưu tiên sự thuận tiện của các bên và điều kiện thực tế; không nên gây áp lực tâm lý quá mức.',
          },
        ],
        searchHref: '/lien-he',
        searchLabel: 'Đặt lịch xem nhà',
        relatedPaths: ['/tien-ich/ngay-tot', '/tien-ich/lich-am-duong', '/lien-he'],
      },
      {
        id: 'couple-age',
        slug: 'xem-tuoi-vo-chong',
        title: 'Xem tuổi vợ chồng',
        metaTitle: 'Xem tuổi vợ chồng: cung mệnh, ngũ hành tham khảo',
        metaDescription:
          'So sánh cung mệnh và ngũ hành nạp âm của hai người theo năm sinh. Nội dung tham khảo, không kết luận hạnh phúc hay hôn nhân.',
        primaryKeyword: 'xem tuổi vợ chồng',
        intro:
          'Công cụ so sánh can chi, nạp âm và cung mệnh của hai người. Kết quả chỉ mang tính tham khảo văn hóa, không phán xét mối quan hệ.',
        highlights: ['Can chi', 'Nạp âm', 'Cung mệnh', 'Tham khảo'],
        sections: [
          {
            id: 'y-nghia',
            title: 'Ý nghĩa tham khảo',
            paragraphs: [
              'Ngũ hành tương sinh (Kim–Thủy, Thủy–Mộc, Mộc–Hỏa, Hỏa–Thổ, Thổ–Kim) được xem là thuận; tương khắc cần cân bằng bằng bố trí không gian. Đây không phải cơ sở khoa học để đánh giá hôn nhân.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Tuổi khắc nhau có nên kết hôn?',
            answer: 'Có. Yếu tố quan trọng là hiểu biết, chia sẻ và tài chính. Tử vi chỉ là tham khảo, không nên thay đổi quyết định lớn.',
          },
          {
            question: 'Tính theo năm sinh âm hay dương?',
            answer: 'Theo năm sinh âm lịch. Nếu sinh trước Tết, dùng năm âm lịch trước để tra can chi.',
          },
        ],
        searchHref: '/nam-hoa-xuan/nha-pho',
        searchLabel: 'Xem nhà phố cho gia đình',
        relatedPaths: ['/tien-ich/huong-nha-theo-tuoi', '/tien-ich/cung-menh', '/kien-thuc/phong-thuy'],
      },
      {
        id: 'cung-menh',
        slug: 'cung-menh',
        title: 'Tra cung mệnh, can chi',
        metaTitle: 'Tra cung mệnh, can chi theo năm sinh',
        metaDescription:
          'Tra can chi, nạp âm và cung mệnh (Bát trạch) theo năm sinh và giới tính. Dùng tham khảo khi chọn hướng và bố trí nhà.',
        primaryKeyword: 'tra cung mệnh',
        intro:
          'Một trang tra nhanh ba thông tin: can chi năm sinh, mệnh nạp âm và cung mệnh Bát trạch.',
        highlights: ['Can chi', 'Nạp âm', 'Cung mệnh', 'Đông/Tây tứ mệnh'],
        sections: [
          {
            id: 'giai-thich',
            title: 'Ba khái niệm khác nhau',
            paragraphs: [
              'Can chi là tên năm theo chu kỳ 60. Nạp âm gắn can chi với một hành. Cung mệnh Bát trạch dùng để xem hướng. Không nên dùng lẫn để đưa ra kết luận cứng.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Cung mệnh và mệnh nạp âm khác nhau thế nào?',
            answer: 'Cung mệnh dùng cho hướng Bát trạch; nạp âm dùng cho ngũ hành bản mệnh. Hai hệ tính khác nhau và có thể không trùng hành.',
          },
          {
            question: 'Giới tính ảnh hưởng gì?',
            answer: 'Cung mệnh Bát trạch tính khác nhau cho nam và nữ. Nạp âm và can chi thì không phụ thuộc giới tính.',
          },
        ],
        searchHref: '/tien-ich/huong-nha-theo-tuoi',
        searchLabel: 'Xem hướng nhà theo tuổi',
        relatedPaths: ['/tien-ich/huong-nha-theo-tuoi', '/tien-ich/menh-ngu-hanh', '/tien-ich/sao-han'],
      },
      {
        id: 'sao-han',
        slug: 'sao-han',
        title: 'Sao hạn theo năm',
        metaTitle: 'Xem sao hạn theo tuổi và năm 2026',
        metaDescription:
          'Tra sao hạn theo tuổi mụ, năm xem và giới tính. Nội dung tham khảo, không dự báo sức khỏe hay tài lộc.',
        primaryKeyword: 'xem sao hạn',
        intro:
          'Chín sao hạn luân phiên theo tuổi. Công cụ tra sao của năm để tham khảo, kèm lưu ý không dự báo vận mệnh.',
        highlights: ['9 sao', 'Theo tuổi', 'Nam/nữ', 'Tham khảo'],
        sections: [
          {
            id: 'luu-y',
            title: 'Lưu ý',
            paragraphs: [
              'Sao hạn là quan niệm dân gian, không phải dự báo khoa học. Không nên lo lắng hoặc thay đổi kế hoạch sống chỉ vì một sao hạn.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Sao hạn có ảnh hưởng sức khỏe?',
            answer: 'Không có bằng chứng khoa học. Sức khỏe phụ thuộc dinh dưỡng, vận động, khám định kỳ và môi trường sống.',
          },
          {
            question: 'Tuổi tính theo âm hay dương?',
            answer: 'Công cụ dùng tuổi mụ (năm xem − năm sinh + 1), theo cách tính dân gian.',
          },
        ],
        searchHref: '/lien-he',
        searchLabel: 'Liên hệ tư vấn',
        relatedPaths: ['/tien-ich/cung-menh', '/tien-ich/xem-tuoi-vo-chong', '/tien-ich/la-so-tu-vi'],
      },
      {
        id: 'la-so',
        slug: 'la-so-tu-vi',
        title: 'Lá số tử vi cơ bản',
        metaTitle: 'Lá số tử vi cơ bản: can chi, cung mệnh, sao hạn',
        metaDescription:
          'Tổng hợp can chi năm sinh, nạp âm, cung mệnh và sao hạn theo năm. Bản cơ bản tham khảo, không thay lá số chuyên sâu.',
        primaryKeyword: 'lá số tử vi cơ bản',
        intro:
          'Bản tổng hợp cơ bản gồm can chi, nạp âm, cung mệnh và sao hạn. Đây không phải lá số 12 cung đầy đủ; nội dung chỉ để tham khảo.',
        highlights: ['Can chi', 'Nạp âm', 'Cung mệnh', 'Sao hạn'],
        sections: [
          {
            id: 'gioi-han',
            title: 'Giới hạn của bản cơ bản',
            paragraphs: [
              'Lá số tử vi đầy đủ cần ngày giờ sinh, an sao theo 12 cung và luận giải chuyên sâu. Bản này chỉ tổng hợp các thông tin năm sinh để tham khảo nhanh, không đưa ra dự báo.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Có cần nhập giờ sinh không?',
            answer: 'Bản cơ bản không cần giờ sinh. Lá số đầy đủ cần giờ sinh chính xác; nên tìm chuyên gia nếu muốn luận giải sâu.',
          },
          {
            question: 'Kết quả có dự báo tương lai?',
            answer: 'Không. Công cụ chỉ tổng hợp thông tin tham khảo. Không cam kết tài lộc, sức khỏe hay kết quả giao dịch.',
          },
        ],
        searchHref: '/lien-he',
        searchLabel: 'Liên hệ tư vấn',
        relatedPaths: ['/tien-ich/cung-menh', '/tien-ich/sao-han', '/tien-ich/lich-am-duong'],
      },
    ],
  },
  {
    id: 'sale',
    title: 'Công cụ cho sale',
    description: 'Tạo tiêu đề/caption tin đăng, so sánh tài sản và checklist pháp lý trước khi đăng bán.',
    tools: [
      {
        id: 'ad-copy',
        slug: 'tao-tieu-de-tin',
        title: 'Tạo tiêu đề và caption tin đăng',
        metaTitle: 'Tạo tiêu đề, caption tin đăng BĐS nhanh',
        metaDescription:
          'Tạo tiêu đề và caption tin đăng bất động sản từ loại hình, khu vực, diện tích, giá và điểm nổi bật. Chỉnh sửa trước khi đăng.',
        primaryKeyword: 'tạo tiêu đề tin đăng bất động sản',
        intro:
          'Nhập thông tin cơ bản để tạo tiêu đề và caption gợi ý. Nội dung được tạo phía client, không gửi dữ liệu đi đâu; luôn kiểm tra trước khi đăng.',
        highlights: ['Tiêu đề', 'Caption', 'Không gửi dữ liệu', 'Chỉnh sửa được'],
        sections: [
          {
            id: 'nguyen-tac',
            title: 'Nguyên tắc viết tin',
            paragraphs: [
              'Tiêu đề nêu loại hình, khu vực, diện tích và điểm khác biệt. Caption trả lời nhanh: ở đâu, bao nhiêu, pháp lý, điểm mạnh. Không dùng từ ngữ gây hiểu lầm hoặc cam kết không có căn cứ.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Nội dung tạo ra có được đăng ngay?',
            answer: 'Nên chỉnh sửa theo thực tế tài sản và kiểm tra pháp lý trước khi đăng. Công cụ không thay thế trách nhiệm của người đăng tin.',
          },
          {
            question: 'Dữ liệu nhập có được lưu?',
            answer: 'Không. Công cụ xử lý ngay trên trình duyệt và không gửi dữ liệu lên máy chủ.',
          },
        ],
        searchHref: '/my/properties',
        searchLabel: 'Đăng tin ngay',
        relatedPaths: ['/my/properties', '/lien-he', '/tien-ich/checklist-phap-ly'],
      },
      {
        id: 'compare-assets',
        slug: 'bang-so-sanh',
        title: 'So sánh tài sản',
        metaTitle: 'Bảng so sánh tài sản BĐS: giá/m², lợi suất',
        metaDescription:
          'So sánh 2–3 tài sản theo giá, diện tích, giá/m² và tiền thuê dự kiến để chọn phương án phù hợp.',
        primaryKeyword: 'so sánh tài sản bất động sản',
        intro:
          'Nhập thông tin các tài sản đang cân nhắc để so sánh giá/m² và lợi suất cho thuê. Kết quả giúp trao đổi với khách hàng rõ ràng hơn.',
        highlights: ['2–3 tài sản', 'Giá/m²', 'Lợi suất', 'Bảng so sánh'],
        sections: [
          {
            id: 'cach-so-sanh',
            title: 'Cách so sánh công bằng',
            paragraphs: [
              'Chỉ so sánh cùng loại hình và khu vực. Quy về giá/m², sau đó điều chỉnh theo hướng, pháp lý và tình trạng tài sản. Lợi suất cho thuê chỉ áp dụng khi có dữ liệu thuê thực tế.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Có nên so sánh đất nền với căn hộ?',
            answer: 'Không nên so trực tiếp. Hai loại hình có rủi ro, thanh khoản và dòng tiền khác nhau. Chỉ so sánh để tham khảo nếu biết rõ khác biệt.',
          },
          {
            question: 'Lợi suất dùng giá thuê nào?',
            answer: 'Dùng giá thuê thực tế cùng khu vực, trừ chi phí vận hành và tỷ lệ trống. Không dùng giá thuê kỳ vọng chưa kiểm chứng.',
          },
        ],
        searchHref: '/bat-dong-san',
        searchLabel: 'Xem danh sách tài sản',
        relatedPaths: ['/tien-ich/gia-m2', '/tien-ich/loi-suat-cho-thue', '/bat-dong-san'],
      },
      {
        id: 'legal-checklist',
        slug: 'checklist-phap-ly',
        title: 'Checklist pháp lý trước khi đăng bán',
        metaTitle: 'Checklist pháp lý nhà đất trước khi đăng bán',
        metaDescription:
          'Danh sách kiểm tra pháp lý trước khi đăng bán: sổ, quy hoạch, thế chấp, chủ sở hữu, hiện trạng và hợp đồng đặt cọc.',
        primaryKeyword: 'checklist pháp lý nhà đất',
        intro:
          'Checklist tương tác giúp sale và chủ nhà rà soát giấy tờ trước khi đăng tin, giảm rủi ro tranh chấp và mất thời gian giao dịch.',
        highlights: ['Sổ hồng', 'Quy hoạch', 'Thế chấp', 'Đặt cọc'],
        sections: [
          {
            id: 'thu-tu',
            title: 'Thứ tự kiểm tra',
            paragraphs: [
              'Bắt đầu từ chủ sở hữu và sổ, sau đó kiểm tra quy hoạch, thế chấp và hiện trạng. Cuối cùng rà soát hợp đồng đặt cọc và điều kiện sang tên. Mỗi mục nên có ảnh chụp hoặc bản sao lưu.',
            ],
          },
        ],
        faqs: [
          {
            question: 'Checklist có thay thế công chứng viên?',
            answer: 'Không. Đây là công cụ rà soát nhanh. Giao dịch chính thức cần công chứng và có thể cần luật sư kiểm tra hồ sơ.',
          },
          {
            question: 'Nếu thiếu giấy tờ thì sao?',
            answer: 'Không nên đăng bán hoặc nhận cọc khi chưa xác minh. Ghi rõ điều kiện hoàn cọc nếu phát hiện vấn đề pháp lý.',
          },
        ],
        searchHref: '/kien-thuc/phap-ly',
        searchLabel: 'Đọc hướng dẫn pháp lý',
        relatedPaths: ['/kien-thuc/phap-ly', '/tien-ich/thue-phi-sang-ten', '/my/properties'],
      },
    ],
  },
];

export const TOOL_DEFS: ToolDef[] = TOOL_GROUPS.flatMap(group => group.tools);

export const TOOL_BY_SLUG: Record<string, ToolDef> = Object.fromEntries(
  TOOL_DEFS.map(tool => [`${TOOL_BASE}/${tool.slug}`, tool]),
);

export const TOOL_BY_ID: Record<string, ToolDef> = Object.fromEntries(
  TOOL_DEFS.map(tool => [tool.id, tool]),
);

export function toolPath(tool: ToolDef): string {
  return `${TOOL_BASE}/${tool.slug}`;
}

const OCCULT_GROUP_IDS: ToolGroupId[] = ['phong-thuy', 'lich-tu-vi'];

export function isOccultTool(toolId: string): boolean {
  return TOOL_GROUPS.some(
    group => OCCULT_GROUP_IDS.includes(group.id) && group.tools.some(tool => tool.id === toolId),
  );
}
