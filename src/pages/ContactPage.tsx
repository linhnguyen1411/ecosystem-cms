import SeoHead from '../components/seo/SeoHead';
import Breadcrumbs from '../components/seo/Breadcrumbs';
import LeadCaptureForm from '../components/LeadCaptureForm';
import { CONTACT, CONTACT_PAGE, PRIMARY_CTA, SITE, getSiteOrigin } from '../seo/siteConfig';
import { buildBreadcrumbSchema, buildDefaultPageSchemas } from '../seo/schemas';

const breadcrumbs = [
  { name: 'Trang chủ', path: '/' },
  { name: 'Liên hệ', path: '/lien-he' },
];

export default function ContactPage() {
  const origin = getSiteOrigin();
  const schemas = [
    ...buildDefaultPageSchemas(breadcrumbs, origin, CONTACT_PAGE),
    buildBreadcrumbSchema(breadcrumbs, origin),
  ];

  return (
    <>
      <SeoHead
        title="Liên Hệ Tư Vấn BĐS Đà Nẵng | Hằng Lê BĐS Đà Nẵng"
        description={`Liên hệ ${CONTACT_PAGE.representative} — House & Life: hotline ${CONTACT_PAGE.phoneDisplay}, ${CONTACT_PAGE.phoneSecondaryDisplay}, Zalo, Messenger. Tư vấn nhà phố, đất nền Nam Hòa Xuân, căn hộ bán & cho thuê Đà Nẵng.`}
        path="/lien-he"
        schemas={schemas}
      />
      <div className="mx-auto max-w-5xl px-4 py-10">
        <Breadcrumbs items={breadcrumbs} className="mb-6" />
        <h1 className="text-3xl font-extrabold text-slate-950">Liên hệ tư vấn</h1>
        <p className="mt-3 text-slate-600">
          {PRIMARY_CTA} — điền form hoặc gọi trực tiếp. Thời gian phản hồi: trong ngày làm việc.
        </p>

        <div className="mt-10 grid gap-10 lg:grid-cols-2">
          <div className="space-y-6">
            <div className="rounded-xl border border-slate-200 bg-white p-6">
              <h2 className="font-bold text-slate-950">Thông tin liên hệ</h2>
              <dl className="mt-4 space-y-3 text-sm">
                <div>
                  <dt className="text-slate-500">Người phụ trách</dt>
                  <dd className="font-semibold">{CONTACT_PAGE.representative}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Liên hệ</dt>
                  <dd>
                    <a href={`tel:${CONTACT_PAGE.phoneTel}`} className="inline-flex min-h-6 items-center font-bold text-invest-blue">
                      {CONTACT_PAGE.phoneDisplay}
                    </a>
                    {' / '}
                    <a href={`tel:${CONTACT_PAGE.phoneSecondaryTel}`} className="inline-flex min-h-6 items-center font-bold text-invest-blue">
                      {CONTACT_PAGE.phoneSecondaryDisplay}
                    </a>
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Email</dt>
                  <dd>
                    <a href={`mailto:${CONTACT_PAGE.email}`} className="inline-flex min-h-6 items-center break-all text-invest-blue">
                      {CONTACT_PAGE.email}
                    </a>
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Website</dt>
                  <dd>{SITE.brand}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Facebook</dt>
                  <dd>
                    <a href={CONTACT_PAGE.facebook} target="_blank" rel="noreferrer" className="inline-flex min-h-6 items-center break-all text-invest-blue">
                      {CONTACT_PAGE.facebookDisplay}
                    </a>
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Vị trí</dt>
                  <dd>
                    <a href={CONTACT_PAGE.mapLink} target="_blank" rel="noreferrer" className="inline-flex min-h-6 items-center text-invest-blue">
                      {CONTACT_PAGE.address}
                    </a>
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Giờ làm việc</dt>
                  <dd>{CONTACT.workingHours}</dd>
                </div>
              </dl>
              <div className="mt-6 flex flex-wrap gap-2">
                <a href={CONTACT_PAGE.zalo} className="inline-flex min-h-11 items-center rounded-lg bg-blue-600 px-4 py-2 text-sm font-bold text-white">
                  Chat Zalo
                </a>
                <a href={CONTACT_PAGE.messenger} className="inline-flex min-h-11 items-center rounded-lg bg-sky-600 px-4 py-2 text-sm font-bold text-white">
                  Messenger
                </a>
              </div>
            </div>
            <div className="overflow-hidden rounded-xl border border-slate-200">
              <iframe
                title="Bản đồ Cora Tower Nguyễn Phước Lan"
                src={CONTACT_PAGE.mapEmbed}
                className="h-64 w-full border-0"
                loading="lazy"
                referrerPolicy="no-referrer-when-downgrade"
              />
            </div>
          </div>
          <LeadCaptureForm source="contact-page" />
        </div>
      </div>
    </>
  );
}
