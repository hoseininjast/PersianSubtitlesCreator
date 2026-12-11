<template>
  <svg
    width="42"
    height="42"
    viewBox="0 0 512 512"
    fill="none"
    aria-hidden="true"
    class="brand-mark"
  >
    <defs>
      <linearGradient id="brand-bg" x1="56" y1="24" x2="464" y2="500" gradientUnits="userSpaceOnUse">
        <stop stop-color="#12263A" />
        <stop offset="1" stop-color="#07111D" />
      </linearGradient>
      <linearGradient id="brand-play" x1="133" y1="195" x2="216" y2="277" gradientUnits="userSpaceOnUse">
        <stop stop-color="#FFD36E" />
        <stop offset="1" stop-color="#F0A72F" />
      </linearGradient>
    </defs>
    <rect width="512" height="512" rx="116" fill="url(#brand-bg)" />
    <path
      d="M138 94H374C418 94 453 129 453 173V310C453 354 418 389 374 389H260L196 438L207 389H138C94 389 59 354 59 310V173C59 129 94 94 138 94Z"
      fill="#173147"
      stroke="#FFFFFF"
      stroke-opacity=".12"
      stroke-width="2"
    />
    <path
      d="M139 194C139 187 147 182 153 186L207 219C213 223 213 232 207 235L153 268C147 272 139 268 139 261V194Z"
      fill="url(#brand-play)"
    />
    <rect x="238" y="198" width="146" height="20" rx="10" fill="#F7FAFC" />
    <rect x="238" y="242" width="112" height="20" rx="10" fill="#38D6C4" />
    <rect x="238" y="286" width="132" height="20" rx="10" fill="#F7FAFC" opacity=".64" />
  </svg>
</template>
