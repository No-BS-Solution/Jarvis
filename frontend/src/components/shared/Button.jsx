import React, { useState } from 'react';

/**
 * Design-system button. Variants: primary | ghost | danger.
 * Sizes: sm (28px) | md (32px) | lg (48px).
 */
const VARIANTS = {
  primary: {
    base: { background: 'var(--accent)', color: 'var(--text-inverse)', border: '1px solid var(--accent)' },
    hover: { background: 'var(--accent-hover)', borderColor: 'var(--accent-hover)' },
  },
  ghost: {
    base: { background: 'transparent', color: 'var(--text-secondary)', border: '1px solid var(--border-default)' },
    hover: { background: 'var(--bg-hover)', color: 'var(--text-primary)' },
  },
  accentGhost: {
    base: { background: 'var(--accent-dim)', color: 'var(--accent)', border: '1px solid transparent' },
    hover: { background: 'rgba(245,166,35,0.2)' },
  },
  danger: {
    base: { background: 'transparent', color: 'var(--status-error)', border: '1px solid rgba(239,68,68,0.4)' },
    hover: { background: 'rgba(239,68,68,0.12)' },
  },
};

const HEIGHTS = { sm: 28, md: 32, lg: 48 };

export default function Button({
  variant = 'ghost',
  size = 'md',
  icon = null,
  children,
  disabled = false,
  fullWidth = false,
  style = {},
  ...rest
}) {
  const [hover, setHover] = useState(false);
  const v = VARIANTS[variant] || VARIANTS.ghost;
  const height = HEIGHTS[size] || 32;

  return (
    <button
      disabled={disabled}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 6,
        height,
        padding: size === 'lg' ? '0 20px' : '0 12px',
        width: fullWidth ? '100%' : undefined,
        borderRadius: 'var(--radius-sm)',
        fontSize: size === 'lg' ? 15 : 13,
        fontWeight: 500,
        cursor: disabled ? 'not-allowed' : 'pointer',
        opacity: disabled ? 0.45 : 1,
        transition: 'all var(--duration-ui) var(--ease-ui)',
        ...v.base,
        ...(hover && !disabled ? v.hover : {}),
        ...style,
      }}
      {...rest}
    >
      {icon}
      {children}
    </button>
  );
}
