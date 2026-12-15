import React, { useEffect } from 'react';
import { Outlet } from 'react-router-dom';
import PublicHeader from './PublicHeader';
import PublicSiteFooter from './PublicSiteFooter';
import FloatingContactRail from './FloatingContactRail';
import { captureShortLinkFromUrl } from '../../utils/shortLinkAttribution';

export default function PublicSiteLayout({ children }: { children?: React.ReactNode }) {
  useEffect(() => {
    captureShortLinkFromUrl();
  }, []);

  return (
    <div className="public-shell min-h-screen">
      <PublicHeader />

      <main id="main-content">{children ?? <Outlet />}</main>

      <PublicSiteFooter />

      <FloatingContactRail
        trackingSource="layout_floating"
        ask={{ label: 'Nhận danh sách đầu tư', href: '/lien-he' }}
      />
    </div>
  );
}
