import { Menu, ShoppingBag, User, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import type { UserProfile } from '../types';

interface NavbarProps {
  activeSection: string;
  cartCount: number;
  user: UserProfile | null;
  onNavigate: (sectionId: string) => void;
  onOpenCart: () => void;
  onOpenAuth: () => void;
}

const NAV_LINKS = [
  { id: 'home', label: 'Home' },
  { id: 'about', label: 'About Us' },
  { id: 'features', label: 'Why Us' },
  { id: 'blog', label: 'Blog' },
  { id: 'faq', label: 'FAQ' },
  { id: 'contact', label: 'Contact' },
];

export function Navbar({
  activeSection,
  cartCount,
  user,
  onNavigate,
  onOpenCart,
  onOpenAuth,
}: NavbarProps) {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 24);
    handleScroll();
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  const handleLinkClick = (id: string) => {
    setMobileOpen(false);
    onNavigate(id);
  };

  return (
    <header
      className={`fixed top-0 inset-x-0 z-40 transition-colors duration-200 ${
        scrolled || mobileOpen
          ? 'bg-[#0b1906]/92 backdrop-blur-md border-b border-white/[0.08]'
          : 'bg-transparent border-b border-transparent'
      }`}
    >
      <div className="max-w-[1280px] mx-auto px-5 sm:px-7 lg:px-12 h-[74px] flex items-center justify-between gap-4 lg:gap-8">
        {/* Zone 1: Brand wordmark */}
        <a
          href="#home"
          onClick={(e) => {
            e.preventDefault();
            handleLinkClick('home');
          }}
          className="text-[19px] font-bold tracking-[-0.02em] text-[#f6f9f2] hover:text-white transition-colors whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/60 rounded"
        >
          Twiggy
        </a>

        {/* Zone 2: Primary navigation links */}
        <nav
          aria-label="Primary"
          className="hidden md:flex items-center gap-5 lg:gap-9 text-[14px] lg:text-[14.5px] font-medium"
        >
          {NAV_LINKS.map((link) => {
            const isActive = activeSection === link.id;
            return (
              <a
                key={link.id}
                href={`#${link.id}`}
                onClick={(e) => {
                  e.preventDefault();
                  handleLinkClick(link.id);
                }}
                className={`relative py-1 transition-colors whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/60 rounded ${
                  isActive
                    ? 'text-white font-semibold'
                    : 'text-[#c4d1ba] hover:text-white'
                }`}
              >
                {link.label}
                {isActive && (
                  <span
                    aria-hidden="true"
                    className="absolute left-0 right-0 -bottom-0.5 h-[1.5px] bg-white/80 rounded-full"
                  />
                )}
              </a>
            );
          })}
        </nav>

        {/* Zone 3: Bag + Primary Log in action */}
        <div className="hidden md:flex items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={onOpenCart}
            aria-label={`Open order bag (${cartCount} items)`}
            className="relative inline-flex items-center justify-center gap-2 h-10 px-3 rounded-xl text-[#d7e2cf] hover:text-white hover:bg-white/[0.08] transition-colors whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/60"
          >
            <ShoppingBag className="w-[18px] h-[18px]" strokeWidth={1.85} />
            {cartCount > 0 && (
              <span className="text-[12.5px] font-semibold tabular-nums text-white bg-[#4b7c31] px-2 py-0.5 rounded-md leading-none">
                {cartCount}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={onOpenAuth}
            className="inline-flex items-center justify-center gap-2 h-10 px-6 rounded-xl bg-white text-[#102209] hover:bg-[#e9f2e2] text-[14px] font-semibold transition-colors whitespace-nowrap shrink-0 shadow-[0_6px_18px_rgba(0,0,0,0.22)] focus:outline-none focus-visible:ring-2 focus-visible:ring-white/80"
          >
            {user ? (
              <>
                <User className="w-4 h-4" strokeWidth={2} />
                <span className="max-w-[110px] truncate">
                  {user.name.split(' ')[0]}
                </span>
              </>
            ) : (
              'Log in'
            )}
          </button>
        </div>

        {/* Mobile Controls */}
        <div className="flex md:hidden items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={onOpenCart}
            aria-label={`Open order bag (${cartCount} items)`}
            className="relative inline-flex items-center justify-center w-11 h-11 rounded-xl text-[#e7eee1] hover:bg-white/10 transition-colors"
          >
            <ShoppingBag className="w-5 h-5" strokeWidth={1.85} />
            {cartCount > 0 && (
              <span className="absolute top-1 right-0.5 min-w-[18px] h-[18px] px-1 rounded-full bg-white text-[#0f2209] ring-2 ring-[#0b1906] text-[10.5px] font-bold tabular-nums flex items-center justify-center leading-none">
                {cartCount}
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={mobileOpen}
            className="inline-flex items-center justify-center w-11 h-11 rounded-xl text-[#f4f7f0] hover:bg-white/10 transition-colors"
          >
            {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {/* Mobile Navigation Drawer */}
      {mobileOpen && (
        <div className="md:hidden bg-[#0c1c07]/98 border-t border-white/10 px-5 pt-3 pb-6 space-y-2">
          <nav aria-label="Mobile" className="flex flex-col">
            {NAV_LINKS.map((link) => {
              const isActive = activeSection === link.id;
              return (
                <a
                  key={link.id}
                  href={`#${link.id}`}
                  onClick={(e) => {
                    e.preventDefault();
                    handleLinkClick(link.id);
                  }}
                  className={`py-3 px-3 rounded-xl text-[15px] font-medium transition-colors ${
                    isActive
                      ? 'bg-[#213b17] text-white'
                      : 'text-[#cad7c0] hover:bg-white/5 hover:text-white'
                  }`}
                >
                  {link.label}
                </a>
              );
            })}
          </nav>
          <div className="pt-3 border-t border-white/10 flex flex-col gap-2.5">
            <button
              type="button"
              onClick={() => {
                setMobileOpen(false);
                onOpenAuth();
              }}
              className="w-full h-11 rounded-xl bg-white text-[#102209] font-semibold text-[14.5px] flex items-center justify-center gap-2"
            >
              {user ? (
                <>
                  <User className="w-4 h-4" />
                  <span>{user.name}</span>
                </>
              ) : (
                'Log in'
              )}
            </button>
          </div>
        </div>
      )}
    </header>
  );
}
