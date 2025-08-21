import React from "react";
import phoneSvg from "./assets/phone.svg";
import pkSvg from "./assets/pk.svg";
import { ContainerScroll } from "./ui/container-scroll-animation";
import Iphone15Pro from "./Iphone15Pro";

export function HeroScrollDemo() {
  const [isMobile, setIsMobile] = React.useState(false);
  const [isLightboxOpen, setLightboxOpen] = React.useState(false);

  React.useEffect(() => {
    const update = () => setIsMobile(window.innerWidth <= 768);
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);

  const currentSrc = isMobile ? phoneSvg : pkSvg;

  return (
    <div className="hero-scroll-demo">
      <ContainerScroll
        titleComponent={
          <>
            <h1 className="scroll-title-main ">
              <span className="cards-title-emph">Как происходит продвижение?</span><br />
              
              <span className="scroll-title-strong ">Посмотрите на это</span>
            </h1>
          </>
        }
      >
        {isMobile ? (
          <div className="phone-frame" style={{ minHeight: 280, display: 'flex', justifyContent: 'center' }}>
            <Iphone15Pro
              className="dev-phone"
              src={phoneSvg}
              onScreenClick={() => setLightboxOpen(true)}
            />
          </div>
        ) : (
          <div className="tablet-frame" style={{minHeight: 280}}>
            <div className="tablet-bezel">
              <div className="tablet-topbar">
                <span className="tablet-camera" />
              </div>
              <div className="tablet-screen" onClick={() => { if (isMobile) setLightboxOpen(true); }}>
                <picture>
                  <source srcSet={phoneSvg} media="(max-width: 768px)" />
                  <img
                    src={pkSvg}
                    alt="content"
                    className="tablet-screen-media"
                    draggable={false}
                  />
                </picture>
              </div>
            </div>
          </div>
        )}
      </ContainerScroll>
      {isMobile && isLightboxOpen && (
        <div className="mobile-lightbox" role="dialog" aria-modal="true" onClick={() => setLightboxOpen(false)} style={{zIndex: 100000}}>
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
          <img src={currentSrc} alt="content" className="lightbox-media" />
        </div>
      )}
    </div>
  );
}

export default HeroScrollDemo;


