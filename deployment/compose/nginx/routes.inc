client_max_body_size 20m;
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Forwarded-Proto $scheme;

location = /runtime-env.js {
    root /usr/share/nginx/runtime;
    add_header Cache-Control "no-store";
    add_header X-Content-Type-Options "nosniff";
}

location ~ ^/api/(member|course|outing)/(actuator|health|ready|docs|redoc|openapi\.json|swagger-ui|internal|v3/api-docs)(?:/|$) {
    return 404;
}

location /api/member/ {
    proxy_pass http://member/;
}

location /api/course/ {
    proxy_pass http://course/;
}

location /api/outing/ {
    proxy_pass http://outing/;
}

location /api/ {
    return 404;
}

location / {
    proxy_pass http://frontend;
}
