import React, { useState } from 'react';
import { createPortal } from 'react-dom';
import LightRays from './LightRays';
import CardSwap, { Card } from './CardSwap';
import HeroScrollDemo from './HeroScrollDemo';
import NicheDemo from './NicheDemo';
import { SafariDemo } from './Safari';
import Iphone15Pro from './Iphone15Pro';
import razrabPhone from './assets/razrab-phone.svg';
import './App.css';
import SpotlightCard from './SpotlightCard';
import slide1 from './assets/1-slide.jpg';
import slide2 from './assets/2-slide.jpg';
import slide3 from './assets/3-slide.jpg';
import tgImage from './assets/tg.png';
import razrabSvg from './assets/razrab.png';
import pkSvg from './assets/pk.svg';

function App() {
  const rayColors = ["#66ccff", "#33bbff", "#80d4ff"];
  const [rayColorIndex, setRayColorIndex] = useState(0);
  const [isMobileNavOpen, setMobileNavOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const [mobileSlideIndex, setMobileSlideIndex] = useState(0);
  const [route, setRoute] = useState('#home');
  const [isLightboxOpen, setLightboxOpen] = useState(false);
  const cycleRayColor = () => setRayColorIndex((i) => (i + 1) % rayColors.length);
  const currentYear = new Date().getFullYear();

  const scrollToId = (id) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  // simple responsive flag for cards block
  React.useEffect(() => {
    const update = () => setIsMobile(window.innerWidth < 768);
    update();
    window.addEventListener('resize', update);
    return () => window.removeEventListener('resize', update);
  }, []);

  // force scroll to top on route change (no anchors)
  React.useLayoutEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
    document.body.scrollTop = 0;
    document.documentElement.scrollTop = 0;
  }, [route]);

  const mobileSlides = [
    { label: 'Тематика Казино', src: slide1, alt: 'Кейс: Бесплатный' },
    { label: 'Ниша Доменов', src: slide2, alt: 'Кейс: Тест' },
    { label: 'Ниша аккаунтов в играх', src: slide3, alt: 'Кейс: За 1 день' },
  ];

  const handlePrevMobileSlide = () => {
    setMobileSlideIndex((idx) => (idx - 1 + mobileSlides.length) % mobileSlides.length);
  };

  const handleNextMobileSlide = () => {
    setMobileSlideIndex((idx) => (idx + 1) % mobileSlides.length);
  };

  const isDev = route === '#dev';

  return (
    <div className="App">
      {/* Global background light rays (behind header and content) */}
      <div className="rays-global">
        <div style={{ width: '100%', height: '100%', position: 'relative' }}>
          <LightRays
            raysOrigin="top-center"
            raysColor={rayColors[rayColorIndex]}
            raysSpeed={isMobile ? 2.0 : 2.2}
            lightSpread={isMobile ? 1.2 : 1.6}
            rayLength={isMobile ? 1.4 : 1.0}
            followMouse={!isMobile}
            mouseInfluence={isMobile ? 0.0 : 0.2}
            noiseAmount={0.08}
            distortion={0.05}
            intensity={isMobile ? 3.0 : 2.2}
            saturation={isMobile ? 1.1 : 1.0}
            fadeDistance={isMobile ? 1.2 : 1.0}
            className="custom-rays"
          />
        </div>
      </div>

      {/* Header */}
      <header className="header">
        <div className="glass-nav">
          <div className="logo">
            <a href="#" className="header-logo-btn" onClick={(e) => { e.preventDefault(); setRoute('#home'); }}>
              <span className="button-icon" aria-hidden="true">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                  <path d="M4 20L20 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                  <path d="M8 20L20 8" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                  <path d="M12 20L20 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                </svg>
              </span>
              <span className="header-logo-text">TryStopMe</span>
            </a>
          </div>
          <button
            className={isMobileNavOpen ? "burger-button open" : "burger-button"}
            aria-label={isMobileNavOpen ? "Закрыть меню" : "Открыть меню"}
            aria-expanded={isMobileNavOpen}
            aria-controls="mobile-nav"
            onClick={(e) => { e.stopPropagation(); setMobileNavOpen((v) => !v); }}
          >
            <span className="burger-lines" aria-hidden="true"></span>
          </button>
          <nav className="nav">
            <a href="#" className="nav-link" onClick={(e) => { e.preventDefault(); setRoute('#home'); }}>Продвижение</a>
            <a href="#" className="nav-link" onClick={(e) => { e.preventDefault(); setRoute('#dev'); }}>Разработка</a>
            <a href="#" className="nav-link" onClick={(e) => { e.preventDefault(); scrollToId('contact'); }}>Контакты</a>
          </nav>
          {/* Mobile dropdown nav INSIDE header */}
          <nav id="mobile-nav" className={isMobileNavOpen ? "mobile-nav open" : "mobile-nav"} onClick={(e) => e.stopPropagation()}>
            <a href="#" className="nav-link" onClick={(e) => { e.preventDefault(); setRoute('#home'); }}>Продвижение</a>
            <a href="#" className="nav-link" onClick={(e) => { e.preventDefault(); setRoute('#dev'); }}>Разработка</a>
            <a href="#" className="nav-link" onClick={(e) => { e.preventDefault(); scrollToId('contact'); }}>Контакты</a>
          </nav>
        </div>
        {/* Backdrop overlay */}
        <div className={isMobileNavOpen ? "mobile-overlay open" : "mobile-overlay"} onClick={() => setMobileNavOpen(false)} />
      </header>

      {/* Main Content */}
      <main className={'main-content'}>
        {!isDev ? (
          <>
            {/* Section: HERO */}
            <section className="section section-hero">
              <div className="content-overlay">
                <div className="hero-top-button">
                  <button className="background-button" type="button" onClick={cycleRayColor}>
                    <span className="button-icon" aria-hidden="true">
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                        <path d="M4 20L20 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                        <path d="M8 20L20 8" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                        <path d="M12 20L20 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                      </svg>
                    </span>
                    <span>Продвижение и разработка</span>
                  </button>
                </div>
                
                <div className="hero-text">
                  <h1>
                    Приводим клиентов<br />
                    пока вы спите.
                  </h1>
                </div>

                <div className="cta-buttons">
                  <button className="cta-button primary" onClick={() => scrollToId('scroll-demo')}>Начать</button>
                  <button className="cta-button secondary glass" onClick={() => scrollToId('niche-demo')}>Лень читать</button>
                </div>
              </div>
            </section>

            {/* Section: SCROLL DEMO (second block) */}
            <section className="section" id="scroll-demo">
              <HeroScrollDemo />
            </section>

            {/* Section: CARDS demo (third block) */}
            <section className="section section-niche-demo" id="niche-demo">
              <NicheDemo />
            </section>
            
            {/* Section: CARDS demo (fourth block) */}
            <section className="section section-cards">
              <div className="demo-container">
                <div className="cards-copy">
                  <p className="cards-title">
                    Моментальный топ 1 —{' '}
                    <span className="cards-title-emph">нам не важно, чем вы занимаетесь</span>
                  </p>
                 
                </div>

                <div className="cards-deck">
                  {isMobile ? (
                    <div className="mobile-carousel">
                      <div className="mobile-carousel-media">
                        <div className="card-label"><p><span className="card-lamp" aria-hidden="true"></span>{mobileSlides[mobileSlideIndex].label}</p></div>
                        <div className="card-media"><img src={mobileSlides[mobileSlideIndex].src} alt={mobileSlides[mobileSlideIndex].alt} /></div>
                      </div>
                      <div className="mobile-carousel-controls">
                        <button className="mobile-nav-btn" type="button" onClick={handlePrevMobileSlide} aria-label="Предыдущий слайд">‹</button>
                        <div className="mobile-dots" role="tablist" aria-label="Слайды">
                          {mobileSlides.map((_, i) => (
                            <button
                              key={i}
                              className={i === mobileSlideIndex ? 'dot active' : 'dot'}
                              type="button"
                              onClick={() => setMobileSlideIndex(i)}
                              aria-selected={i === mobileSlideIndex}
                              aria-label={`Слайд ${i + 1}`}
                            />
                          ))}
                        </div>
                        <button className="mobile-nav-btn" type="button" onClick={handleNextMobileSlide} aria-label="Следующий слайд">›</button>
                      </div>
                    </div>
                  ) : (
                    <CardSwap
                      width={isMobile ? 320 : 500}
                      height={isMobile ? 200 : 320}
                      cardDistance={50}
                      verticalDistance={40}
                      delay={5000}
                      pauseOnHover={false}
                    >
                      <Card className="one">
                        <div className="card-label">
                          <p>
                            <span className="card-lamp" aria-hidden="true"></span>
                            Тематика Казино
                          </p>
                        </div>
                        <div className="card-media">
                          <img src={slide1} alt="Кейс: Бесплатный" />
                        </div>
                      </Card>
                      <Card className="two">
                        <div className="card-label">
                          <p>
                            <span className="card-lamp" aria-hidden="true"></span>
                            Ниша Доменов
                          </p>
                        </div>
                        <div className="card-media">
                          <img src={slide2} alt="Кейс: Тест" />
                        </div>
                      </Card>
                      <Card className="three">
                        <div className="card-label">
                          <p>
                            <span className="card-lamp" aria-hidden="true"></span>
                            Ниша аккаунтов в играх
                          </p>
                        </div>
                        <div className="card-media">
                          <img src={slide3} alt="Кейс: За 1 день" />
                        </div>
                      </Card>
                    </CardSwap>
                  )}
                </div>
              </div>
            </section>

            {/* Section: CONTACT (Telegram CTA) */}
            <section className="section section-contact" id="contact">
              {isMobile ? (
                <div className="tgcta-center">
                  <p className="contact-title">Переходите в Telegram</p>
<p className="contact-subtitle">Свежие кейсы, инсайты и быстрая связь<br/>с нами — всё в одном месте.</p>                  <div className="tgcta-actions center">
                    <a className="tgcta-btn" href="https://t.me/pro_pf" target="_blank" rel="noopener noreferrer">
                      <span className="tgcta-ico" aria-hidden="true">
                        <svg viewBox="0 0 240 240" width="20" height="20" xmlns="http://www.w3.org/2000/svg"><circle cx="120" cy="120" r="120" fill="#229ED9"/><path d="M175 76c2.2-1 4.8 1.2 4.1 3.6l-24 84.7c-.7 2.4-3.5 3.4-5.6 2l-26.6-17.6-12.8 12.4c-1.4 1.4-3.7.8-4.3-1.1l-9.2-28.4L75 122.7c-2.5-.8-2.6-4.3-.1-5.3L175 76zM143.6 155l20.2-63.7-62.4 40.1 21 6.6 46.3-41.7-35.7 38.7 10.6 20z" fill="#fff"/></svg>
                      </span>
                      <span>Перейти в канал</span>
                    </a>
                    <span className="tgcta-badge"><span className="lamp" aria-hidden="true"></span><span>Бесплатный тест</span></span>
                  </div>
                </div>
              ) : (
                <div className="tgcta">
                  <div className="tgcta-left">
                    <div>
                      <img src={tgImage} alt="Наш Telegram" className="tgcta-img" />
                    </div>
                  </div>
                  <div className="tgcta-right">
                    <p className="contact-title">Переходите в Telegram</p>
  <p className="contact-subtitle">Свежие кейсы, инсайты и быстрая связь<br/>с нами — всё в одном месте.</p>                    <div className="tgcta-actions">
                      <a className="tgcta-btn" href="https://t.me/pro_pf" target="_blank" rel="noopener noreferrer">
                        <span className="tgcta-ico" aria-hidden="true">
                          <svg viewBox="0 0 240 240" width="20" height="20" xmlns="http://www.w3.org/2000/svg"><circle cx="120" cy="120" r="120" fill="#229ED9"/><path d="M175 76c2.2-1 4.8 1.2 4.1 3.6l-24 84.7c-.7 2.4-3.5 3.4-5.6 2l-26.6-17.6-12.8 12.4c-1.4 1.4-3.7.8-4.3-1.1l-9.2-28.4L75 122.7c-2.5-.8-2.6-4.3-.1-5.3L175 76zM143.6 155l20.2-63.7-62.4 40.1 21 6.6 46.3-41.7-35.7 38.7 10.6 20z" fill="#fff"/></svg>
                        </span>
                        <span>Перейти в канал</span>
                      </a>
                      <span className="tgcta-badge"><span className="lamp" aria-hidden="true"></span><span>Бесплатный тест</span></span>
                    </div>
                  </div>
                </div>
              )}
            </section>
          </>
        ) : (
          <>
            {/* Section: DEV INTRO CONTENT (moved first) */}
            <section className="section section-dev-intro">
              <div className="dev-intro-container">
                <div className="dev-intro-content">
                  <h2 className="cards-title">
                    Готовы к <span className="cards-title-emph">запуску?</span>
                  </h2>
                  <p className="dev-intro-subtitle">
                    Разработаем современный сайт, который работает на вас 24/7. 
                    От концепции до успешного запуска — всего за несколько недель.
                  </p>
                  <div className="dev-ticker" aria-label="Особенности разработки">
                    <div className="dev-ticker-track">
                      <span className="dev-ticker-item">⚡ Быстрая загрузка</span>
                      <span className="dev-ticker-item">📱 Адаптивный дизайн</span>
                      <span className="dev-ticker-item">🚀 SEO оптимизация</span>
                      <span className="dev-ticker-item">⚡ Быстрая загрузка</span>
                      <span className="dev-ticker-item">📱 Адаптивный дизайн</span>
                      <span className="dev-ticker-item">🚀 SEO оптимизация</span>
                    </div>
                  </div>
                </div>
              </div>
            </section>

            {/* Device/Safari preview (moved second) */}
            <section className="section dev-page" id="dev">
              <div className="dev-container">
                {isMobile ? (
                  <>
                    <Iphone15Pro
                      className="dev-phone"
                      src={razrabPhone}
                      onScreenClick={() => setLightboxOpen(true)}
                    />
                    {isLightboxOpen && createPortal(
                      <div className="mobile-lightbox" role="dialog" aria-modal="true" onClick={() => setLightboxOpen(false)}>
                        <button
                          type="button"
                          className="lightbox-close"
                          aria-label="Закрыть"
                          onClick={(e) => { e.stopPropagation(); setLightboxOpen(false); }}
                        >
                          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" xmlns="http://www.w3.org/2000/svg">
                            <line x1="18" y1="6" x2="6" y2="18" />
                            <line x1="6" y1="6" x2="18" y2="18" />
                          </svg>
                        </button>
                        <img src={razrabPhone} alt="Разработка (мобил)" className="lightbox-media" />
                      </div>,
                      document.body
                    )}
                  </>
                ) : (
                  <SafariDemo imageSrc={razrabSvg} />
                )}
              </div>
            </section>

                               {/* Section: CONTACT (Telegram CTA) в разделе разработки */}
                   <section className="section section-contact" id="contact">
              {isMobile ? (
                <div className="tgcta-center">
                  <p className="contact-title">Переходите в Telegram</p>
<p className="contact-subtitle">Свежие кейсы, инсайты и быстрая связь<br/>с нами — всё в одном месте.</p>                  <div className="tgcta-actions center">
                    <a className="tgcta-btn" href="https://t.me/pro_pf" target="_blank" rel="noopener noreferrer">
                      <span className="tgcta-ico" aria-hidden="true">
                        <svg viewBox="0 0 240 240" width="20" height="20" xmlns="http://www.w3.org/2000/svg"><circle cx="120" cy="120" r="120" fill="#229ED9"/><path d="M175 76c2.2-1 4.8 1.2 4.1 3.6l-24 84.7c-.7 2.4-3.5 3.4-5.6 2l-26.6-17.6-12.8 12.4c-1.4 1.4-3.7.8-4.3-1.1l-9.2-28.4L75 122.7c-2.5-.8-2.6-4.3-.1-5.3L175 76zM143.6 155l20.2-63.7-62.4 40.1 21 6.6 46.3-41.7-35.7 38.7 10.6 20z" fill="#fff"/></svg>
                      </span>
                      <span>Перейти в канал</span>
                    </a>
                    <span className="tgcta-badge"><span className="lamp" aria-hidden="true"></span><span>Бесплатный тест</span></span>
                  </div>
                </div>
              ) : (
                <div className="tgcta">
                  <div className="tgcta-left">
                    <div>
                      <img src={tgImage} alt="Наш Telegram" className="tgcta-img" />
                    </div>
                  </div>
                  <div className="tgcta-right">
                    <p className="contact-title">Переходите в Telegram</p>
                    <p className="contact-subtitle">Свежие кейсы, инсайты и быстрая связь<br/>с нами — всё в одном месте.</p>
                    <div className="tgcta-actions">
                      <a className="tgcta-btn" href="https://t.me/pro_pf" target="_blank" rel="noopener noreferrer">
                        <span className="tgcta-ico" aria-hidden="true">
                          <svg viewBox="0 0 240 240" width="20" height="20" xmlns="http://www.w3.org/2000/svg"><circle cx="120" cy="120" r="120" fill="#229ED9"/><path d="M175 76c2.2-1 4.8 1.2 4.1 3.6l-24 84.7c-.7 2.4-3.5 3.4-5.6 2l-26.6-17.6-12.8 12.4c-1.4 1.4-3.7.8-4.3-1.1l-9.2-28.4L75 122.7c-2.5-.8-2.6-4.3-.1-5.3L175 76zM143.6 155l20.2-63.7-62.4 40.1 21 6.6 46.3-41.7-35.7 38.7 10.6 20z" fill="#fff"/></svg>
                        </span>
                        <span>Перейти в канал</span>
                      </a>
                      <span className="tgcta-badge"><span className="lamp" aria-hidden="true"></span><span>Бесплатный тест</span></span>
                    </div>
                  </div>
                </div>
              )}
            </section>
          </>
        )}
      </main>

      {/* Footer */}
      <footer className="footer">
        <div className="glass-footer">
          <a href="#" className="header-logo-btn" onClick={(e) => { e.preventDefault(); setRoute('#home'); }}>
            <span className="button-icon" aria-hidden="true">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <path d="M4 20L20 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                <path d="M8 20L20 8" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                <path d="M12 20L20 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
              </svg>
            </span>
            <span className="header-logo-text">TryStopMe</span>
          </a>
          <p className="footer-policy">© {currentYear} TryStopMe · <a href="#policy" className="footer-link">Политика конфиденциальности</a></p>
        </div>
      </footer>
    </div>
  );
}

export default App;
