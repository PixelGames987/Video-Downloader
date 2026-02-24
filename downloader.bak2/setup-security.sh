#!/bin/bash

# Security configuration script for production deployment

echo "Configuring security settings..."

# Set proper file permissions
chmod 755 backend/
chmod 644 backend/*.py
chmod 644 backend/requirements.txt

chmod 755 frontend/
chmod 644 frontend/package.json
chmod -R 644 frontend/src/
chmod -R 644 frontend/public/

# Set cache directory permissions
mkdir -p cache
chmod 755 cache

# Create security headers configuration
cat > security-headers.conf << 'EOF'
# Security Headers
add_header X-Frame-Options "SAMEORIGIN" always;
add_header X-XSS-Protection "1; mode=block" always;
add_header X-Content-Type-Options "nosniff" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Permissions-Policy "geolocation=(), microphone=(), camera=(), payment=()" always;

# Content Security Policy
add_header Content-Security-Policy "
    default-src 'self';
    script-src 'self' 'unsafe-inline';
    style-src 'self' 'unsafe-inline';
    img-src 'self' data: https:;
    font-src 'self' data:;
    connect-src 'self';
    media-src 'self';
    object-src 'none';
    frame-ancestors 'none';
    base-uri 'self';
    form-action 'self';
" always;
EOF

echo "Security configuration complete!"
echo "Make sure to:"
echo "1. Use HTTPS in production"
echo "2. Configure proper firewall rules"
echo "3. Monitor rate limiting logs"
echo "4. Regular security updates"