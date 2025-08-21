import React, { useEffect, useMemo, useState } from 'react';

const exampleNiche = 'продажа слонов';

const baseCities = ['Москва', 'СПб', 'Россия'];
const suffixes = ['цены', 'купить', 'заказать'];

// Telegram bot configuration
const TELEGRAM_BOT_TOKEN = '7476547155:AAHXwV32JXM3RV0mK4Umu8iNznN6dcwxbXw';
const TELEGRAM_CHAT_ID = '-1003054960894';

function generateKeywords(niche) {
  const n = niche.trim() || exampleNiche;
  const items = [];
  baseCities.forEach((city) => items.push(`${n} ${city}`));
  suffixes.forEach((s) => items.push(`${n} ${s}`));
  items.push(`${n} отзывы`);
  items.push(`${n} официальный сайт`);
  return Array.from(new Set(items)).slice(0, 6);
}

// Function to send message to Telegram
async function sendToTelegram(message) {
  try {
    const response = await fetch(`https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        chat_id: TELEGRAM_CHAT_ID,
        text: message,
        parse_mode: 'HTML'
      })
    });
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    return true;
  } catch (error) {
    console.error('Error sending to Telegram:', error);
    return false;
  }
}

const StepHeader = ({ step }) => (
  <div className="niche-steps">
    <span className={step >= 1 ? 'on' : ''}>1</span>
    <span className={step >= 2 ? 'on' : ''}>2</span>
    <span className={step >= 3 ? 'on' : ''}>3</span>
    <span className={step >= 4 ? 'on' : ''}>4</span>
  </div>
);

export default function NicheDemo() {
  const [step, setStep] = useState(1);
  const [niche, setNiche] = useState('');
  const [phone, setPhone] = useState('');
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [finalShown, setFinalShown] = useState(false);
  const [phoneSent, setPhoneSent] = useState(false);

  const keywords = useMemo(() => generateKeywords(niche), [niche]);

  const suggestions = useMemo(() => [
    'продажа слонов',
    'ремонт айфонов',
    'доставка суши',
  ], []);

  const proceedToStep2 = () => {
    if (niche.trim()) {
      // Send notification about first step completion
      sendToTelegram(`🔍 <b>Новая заявка с сайта!</b>\n\n📝 <b>Ниша:</b> ${niche.trim()}\n⏰ <b>Время:</b> ${new Date().toLocaleString('ru-RU')}\n🌐 <b>Источник:</b> Мини-игра на сайте`);
      
      setLoading(true);
      setStep(2);
    }
  };

  const proceedToStep3 = () => {
    setLoading(true);
    setStep(3);
  };

  const proceedToStep4 = () => {
    if (phone.trim()) {
      setLoading(true);
      setStep(4);
    }
  };

  const sendPhone = async () => {
    if (phone.trim() && !phoneSent) {
      // Basic phone validation
      const phoneRegex = /^[\+]?[0-9\s\-\(\)]{10,}$/;
      if (!phoneRegex.test(phone.trim())) {
        alert('Пожалуйста, введите корректный номер телефона');
        return;
      }
      
      setLoading(true);
      
      const message = `📱 <b>Новый номер телефона!</b>\n\n📝 <b>Ниша:</b> ${niche.trim()}\n📞 <b>Телефон:</b> ${phone.trim()}\n⏰ <b>Время:</b> ${new Date().toLocaleString('ru-RU')}\n🌐 <b>Источник:</b> Мини-игра на сайте`;
      
      const success = await sendToTelegram(message);
      
      if (success) {
        setPhoneSent(true);
        setLoading(false);
        setStep(4);
      } else {
        setLoading(false);
        alert('Ошибка отправки. Попробуйте еще раз.');
      }
    }
  };

  useEffect(() => {
    if (step === 2) {
      setFinalShown(false);
      setLoading(true);
      const t = setTimeout(() => setLoading(false), 900);
      return () => clearTimeout(t);
    }
    if (step === 3) {
      setFinalShown(false);
      setLoading(true);
      const t = setTimeout(() => setLoading(false), 900);
      return () => clearTimeout(t);
    }
    if (step === 4) {
      setFinalShown(false);
      setLoading(true);
      const t = setTimeout(() => {
        setLoading(false);
        setFinalShown(true);
      }, 900);
      return () => clearTimeout(t);
    }
  }, [step]);

  return (
    <section className="section section-niche-demo">
      <div className="niche-grid">
        <div className="niche-left">
          <h2 className="scroll-title-main">
            Лень читать картинку выше?<br />
            <span className="scroll-title-strong">Тогда просто пройди
              <span className="cards-title-emph"> мини интерактив</span>
              <span className="arrow-desktop" aria-hidden="true"> </span>
              <span className="arrow-mobile" aria-hidden="true"> 👇</span>
            </span>
          </h2>
        </div>

        <div className="niche-right">
          <div className="niche-card">
            <div className="niche-screen">
            <StepHeader step={step} />

            {step === 1 && (
              <div className="niche-step niche-step-1">
                <p className="niche-step-title">Какая у вас ниша?</p>
                <p className="niche-step-desc">Например: услуги, товары, локальный бизнес. Введите одно-два слова.</p>
                <div className="niche-input-row">
                  <div className="niche-field">
                    <span className="niche-field-icon" aria-hidden="true">
                      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" xmlns="http://www.w3.org/2000/svg">
                        <circle cx="11" cy="11" r="7" />
                        <line x1="21" y1="21" x2="16.65" y2="16.65" />
                      </svg>
                    </span>
                    <input
                      type="text"
                      className="niche-input"
                      placeholder={`Введите нишу`}
                      value={niche}
                      onChange={(e) => setNiche(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter') proceedToStep2(); }}
                    />
                  </div>
                </div>
                <ul className="niche-suggestions">
                  {suggestions.map((s) => (
                    <li key={s}>
                      <button type="button" className="niche-suggestion" onClick={() => setNiche(s)}>{s}</button>
                    </li>
                  ))}
                </ul>
                <button
                  className="niche-btn tablet"
                  onClick={proceedToStep2}
                  disabled={!niche.trim()}
                >
                  Дальше
                </button>
              </div>
            )}

            {step === 2 && (
              <div className="niche-step">
                <p className="niche-step-title">
                  {loading ? 'Собираем ключи…' : `Собранные ключи для «${niche.trim() || exampleNiche}»:`}
                </p>
                <div className="niche-content">
                  {loading ? (
                    <div className="niche-loading">
                      <div className="niche-spinner" />
                    </div>
                  ) : (
                    <ul className="niche-tags">
                      {keywords.map((k) => (
                        <li key={k} className="niche-tag">{k}</li>
                      ))}
                    </ul>
                  )}
                </div>
                <div className="niche-actions">
                  <button className="niche-btn" onClick={() => setStep(1)}>Назад</button>
                  <button
                    className="niche-btn tablet"
                    onClick={proceedToStep3}
                    disabled={loading}
                  >
                    Дальше
                  </button>
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="niche-step niche-step-3">
                <p className="niche-step-title">Оставьте свой номер телефона</p>
                <p className="niche-step-desc">Мы свяжемся с вами и расскажем, как поднять позиции вашего сайта</p>
                <div className="niche-input-row">
                  <div className="niche-field">
                    <span className="niche-field-icon" aria-hidden="true">
                      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" xmlns="http://www.w3.org/2000/svg">
                        <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/>
                      </svg>
                    </span>
                    <input
                      type="tel"
                      className="niche-input"
                      placeholder="+7 (___) ___-__-__"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter') sendPhone(); }}
                    />
                  </div>
                </div>
                <div className="niche-actions">
                  <button className="niche-btn" onClick={() => setStep(2)}>Назад</button>
                  <button
                    className="niche-btn tablet"
                    onClick={sendPhone}
                    disabled={!phone.trim() || loading}
                  >
                    {loading ? 'Отправляем...' : 'Дальше'}
                  </button>
                </div>
              </div>
            )}

            {step === 4 && (
              <div className="niche-step">
                {loading ? (
                  <div className="niche-loading">
                    <div className="niche-spinner" />
                  </div>
                ) : (
                  <div className="niche-final">
                    <div className="niche-final-emoji" aria-hidden="true">🚀</div>
                    <p className="niche-final-title">Почти готово! Вам лишь осталось передать свой сайт на бесплатный тест</p>
                    <p className="niche-final-sub">Всего за 1 день позиции вашего сайта вырастают и клиенты начинают находить вас в поиске.</p>
                    <a 
                      href="https://t.me/pro_pf" 
                      target="_blank" 
                      rel="noopener noreferrer"
                      className="niche-btn primary"
                      style={{ 
                        textDecoration: 'none', 
                        display: 'inline-block',
                        textAlign: 'center',
                        lineHeight: '44px',
                        minHeight: '44px',
                        padding: '0 16px'
                      }}
                    >
                      Передать сайт
                    </a>
                  </div>
                )}
              </div>
            )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}


