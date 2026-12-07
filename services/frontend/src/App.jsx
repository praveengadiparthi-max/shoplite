import { useEffect, useState } from 'react'
import './App.css'

const PRODUCT_API = 'http://localhost:8001'
const ORDER_API = 'http://localhost:8002'
const USER_API = 'http://localhost:8003'

// Simple picture for each product (no image files needed)
const PRODUCT_ICONS = { keyboard: '⌨️', mouse: '🖱️', monitor: '🖥️' }
const TILE_COLORS = ['#ffe8e1', '#e3efff', '#e4f5ea', '#fff3d6', '#efe8ff']

function iconFor(name) {
  return PRODUCT_ICONS[name.toLowerCase()] || '📦'
}

function money(value) {
  return `$${Number(value).toFixed(2)}`
}

// Turn a FastAPI error body into readable text
function errorText(data) {
  return typeof data.detail === 'string' ? data.detail : 'Invalid input (password needs 8+ characters)'
}

// POST JSON without a token (used for /register and /login)
async function postJson(url, body) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  const data = await res.json()
  if (!res.ok) throw new Error(errorText(data))
  return data
}

// The shoplite logo: a shopping bag in a rounded square + the name
function Logo() {
  return (
    <div className="logo">
      <svg className="logo-mark" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="9" fill="currentColor" />
        <path d="M10 12h12l-1 11a2 2 0 0 1-2 1.8h-6A2 2 0 0 1 11 23z"
              fill="none" stroke="#fff" strokeWidth="2" strokeLinejoin="round" />
        <path d="M13 12v-1.5a3 3 0 0 1 6 0V12"
              fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
      </svg>
      <span className="logo-text">shop<span>lite</span></span>
    </div>
  )
}

function App() {
  // The token is read from localStorage so you stay logged in after a refresh
  const [token, setToken] = useState(localStorage.getItem('token'))
  const [me, setMe] = useState(null)
  const [products, setProducts] = useState([])
  const [orders, setOrders] = useState([])
  const [message, setMessage] = useState(null) // { text, type: 'success' | 'error' }
  const [authMode, setAuthMode] = useState('login') // 'login' | 'signup'
  const [busy, setBusy] = useState(false)
  const [checkingOut, setCheckingOut] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  // Cart: a list of { product_id, name, price, quantity }, saved in localStorage
  const [cart, setCart] = useState(() => JSON.parse(localStorage.getItem('cart') || '[]'))

  useEffect(() => {
    localStorage.setItem('cart', JSON.stringify(cart))
  }, [cart])

  function notify(text, type = 'success') {
    setMessage({ text, type })
  }

  // Hide the message after 4 seconds
  useEffect(() => {
    if (!message) return
    const timer = setTimeout(() => setMessage(null), 4000)
    return () => clearTimeout(timer)
  }, [message])

  // Fetch WITH the token; a 401 means the token is bad or expired, so log out
  async function authFetch(url, options = {}) {
    const res = await fetch(url, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
    })
    if (res.status === 401) {
      logout()
      throw new Error('Session expired, please log in again')
    }
    const data = await res.json()
    if (!res.ok) throw new Error(errorText(data))
    return data
  }

  function loadOrders() {
    authFetch(`${ORDER_API}/orders`)
      .then(setOrders)
      .catch((err) => notify(err.message, 'error'))
  }

  // Products are public: load once when the page opens
  useEffect(() => {
    fetch(`${PRODUCT_API}/products`)
      .then((res) => res.json())
      .then(setProducts)
      .catch(() => notify('Could not load products', 'error'))
  }, [])

  // Whenever the token changes (login / logout), load who I am and my orders
  useEffect(() => {
    if (!token) {
      setMe(null)
      setOrders([])
      return
    }
    authFetch(`${USER_API}/me`).then(setMe).catch(() => {})
    loadOrders()
  }, [token])

  // mode is 'login' or 'signup'
  async function handleAuth(mode) {
    setBusy(true)
    try {
      if (mode === 'signup') {
        await postJson(`${USER_API}/register`, { email, password })
      }
      const data = await postJson(`${USER_API}/login`, { email, password })
      localStorage.setItem('token', data.access_token)
      setToken(data.access_token)
      setPassword('')
      notify(mode === 'signup' ? 'Account created. Welcome!' : 'Welcome back!')
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  function logout() {
    localStorage.removeItem('token')
    setToken(null)
  }

  // ---------- Cart ----------
  function addToCart(product) {
    setCart((current) => {
      const line = current.find((l) => l.product_id === product.id)
      if (line) {
        return current.map((l) =>
          l.product_id === product.id ? { ...l, quantity: l.quantity + 1 } : l)
      }
      return [...current, { product_id: product.id, name: product.name, price: product.price, quantity: 1 }]
    })
    notify(`${product.name} added to cart`)
  }

  // delta is +1 or -1; a line that reaches 0 is removed
  function changeQuantity(productId, delta) {
    setCart((current) => current
      .map((l) => (l.product_id === productId ? { ...l, quantity: l.quantity + delta } : l))
      .filter((l) => l.quantity > 0))
  }

  function removeFromCart(productId) {
    setCart((current) => current.filter((l) => l.product_id !== productId))
  }

  // Checkout sends the whole cart as ONE order: {"items": [{product_id, quantity}, ...]}
  async function checkout() {
    setCheckingOut(true)
    try {
      const order = await authFetch(`${ORDER_API}/orders`, {
        method: 'POST',
        body: JSON.stringify({
          items: cart.map((l) => ({ product_id: l.product_id, quantity: l.quantity })),
        }),
      })
      setCart([])
      loadOrders()
      notify(`Order #${order.id} placed: ${order.items.length} item(s), ${money(order.total)}`)
    } catch (err) {
      notify(err.message, 'error') // the cart is kept, so you can try again
    } finally {
      setCheckingOut(false)
    }
  }

  const cartCount = cart.reduce((sum, l) => sum + l.quantity, 0)
  const cartTotal = cart.reduce((sum, l) => sum + l.price * l.quantity, 0)
  const orderTotal = orders.reduce((sum, o) => sum + o.total, 0)

  function quantityInCart(productId) {
    const line = cart.find((l) => l.product_id === productId)
    return line ? line.quantity : 0
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <Logo />
          <div className="user">
            <button className="cart-pill" aria-label={`Cart, ${cartCount} items`}
                    onClick={() => document.getElementById('cart').scrollIntoView({ behavior: 'smooth' })}>
              🛒 <span>{cartCount}</span>
            </button>
            {token ? (
              <>
                <span className="avatar">{me ? me.email[0].toUpperCase() : '·'}</span>
                <span className="user-email">{me ? me.email : '...'}</span>
                <button className="btn btn-ghost" onClick={logout}>Log out</button>
              </>
            ) : (
              <span className="guest">Browsing as guest</span>
            )}
          </div>
        </div>
      </header>

      <section className="hero">
        <h1>Everyday tech, <span>delivered.</span></h1>
        <p>Add things to your cart and check out when you're ready.</p>
      </section>

      <main className="layout">
        <section>
          <h2 className="section-title">Products</h2>
          <div className="product-grid">
            {products.map((p, i) => {
              const inCart = quantityInCart(p.id)
              return (
                <article className="product-card" key={p.id}>
                  <div className="product-tile" style={{ background: TILE_COLORS[i % TILE_COLORS.length] }}>
                    <span aria-hidden="true">{iconFor(p.name)}</span>
                    {inCart > 0 && <span className="in-cart">{inCart} in cart</span>}
                  </div>
                  <div className="product-body">
                    <h3>{p.name}</h3>
                    <p className="price">{money(p.price)}</p>
                    <button className="btn btn-primary btn-block" onClick={() => addToCart(p)}>
                      {inCart > 0 ? 'Add another' : 'Add to cart'}
                    </button>
                  </div>
                </article>
              )
            })}
          </div>
        </section>

        <aside className="sidebar">
          {/* ---------- Cart ---------- */}
          <div className="card" id="cart">
            <div className="card-head">
              <h2>Your cart</h2>
              <span className="badge">{cartCount}</span>
            </div>
            {cart.length === 0 ? (
              <p className="empty">Your cart is empty. Add a product to get started.</p>
            ) : (
              <>
                <ul className="cart-list">
                  {cart.map((l) => (
                    <li key={l.product_id}>
                      <span className="cart-icon" aria-hidden="true">{iconFor(l.name)}</span>
                      <div className="cart-info">
                        <strong>{l.name}</strong>
                        <small>{money(l.price)} × {l.quantity} = {money(l.price * l.quantity)}</small>
                      </div>
                      <div className="qty">
                        <button aria-label={`Remove one ${l.name}`}
                                onClick={() => changeQuantity(l.product_id, -1)}>−</button>
                        <span>{l.quantity}</span>
                        <button aria-label={`Add one ${l.name}`}
                                onClick={() => changeQuantity(l.product_id, 1)}>+</button>
                      </div>
                      <button className="remove" aria-label={`Remove ${l.name} from cart`}
                              onClick={() => removeFromCart(l.product_id)}>×</button>
                    </li>
                  ))}
                </ul>
                <div className="order-total">
                  <span>Subtotal</span>
                  <strong>{money(cartTotal)}</strong>
                </div>
                <button className="btn btn-primary btn-block checkout"
                        onClick={checkout} disabled={!token || checkingOut}>
                  {!token ? 'Log in to check out' : checkingOut ? 'Placing order…' : `Check out · ${money(cartTotal)}`}
                </button>
                <button className="link-btn" onClick={() => setCart([])}>Empty cart</button>
              </>
            )}
          </div>

          {/* ---------- Log in / Sign up, or My orders ---------- */}
          {!token ? (
            <div className="card">
              <div className="tabs" role="tablist">
                <button type="button" role="tab" aria-selected={authMode === 'login'}
                        className={authMode === 'login' ? 'tab active' : 'tab'}
                        onClick={() => setAuthMode('login')}>Log in</button>
                <button type="button" role="tab" aria-selected={authMode === 'signup'}
                        className={authMode === 'signup' ? 'tab active' : 'tab'}
                        onClick={() => setAuthMode('signup')}>Sign up</button>
              </div>
              <form className="form" onSubmit={(e) => { e.preventDefault(); handleAuth(authMode) }}>
                <label>
                  Email
                  <input type="email" placeholder="you@example.com" value={email}
                         onChange={(e) => setEmail(e.target.value)} required />
                </label>
                <label>
                  Password
                  <input type="password" placeholder="8+ characters" value={password}
                         onChange={(e) => setPassword(e.target.value)} required />
                </label>
                <button className="btn btn-primary btn-block" type="submit" disabled={busy}>
                  {busy ? 'Please wait…' : authMode === 'login' ? 'Log in' : 'Create account'}
                </button>
              </form>
            </div>
          ) : (
            <div className="card">
              <div className="card-head">
                <h2>My orders</h2>
                <span className="badge">{orders.length}</span>
              </div>
              {orders.length === 0 ? (
                <p className="empty">No orders yet.</p>
              ) : (
                <>
                  <ul className="order-list">
                    {orders.map((o) => (
                      <li key={o.id}>
                        <div className="order-head">
                          <strong>Order #{o.id}</strong>
                          <span>{money(o.total)}</span>
                        </div>
                        <small>{new Date(o.created_at).toLocaleString()}</small>
                        <ul className="order-items">
                          {o.items.map((it, idx) => (
                            <li key={idx}>
                              <span>{iconFor(it.product_name)} {it.product_name} × {it.quantity}</span>
                              <span>{money(it.line_total)}</span>
                            </li>
                          ))}
                        </ul>
                      </li>
                    ))}
                  </ul>
                  <div className="order-total">
                    <span>Total spent</span>
                    <strong>{money(orderTotal)}</strong>
                  </div>
                </>
              )}
            </div>
          )}
        </aside>
      </main>

      <footer className="footer">shoplite · a DevOps learning project</footer>

      {message && (
        <div className={`toast toast-${message.type}`} role="status">{message.text}</div>
      )}
    </div>
  )
}

export default App
