location ^~ /.well-known/acme-challenge/ {
    root /var/www/certbot;
    try_files $uri =404;
}

location = /gateway-health {
    access_log off;
    default_type text/plain;
    return 200 "ok\n";
}

location / {
    return 301 https://13.124.48.44.nip.io$request_uri;
}
