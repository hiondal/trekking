# Docker DNS refreshes addresses if Compose replaces a container.
resolver 127.0.0.11 valid=10s ipv6=off;

upstream frontend {
    zone frontend 64k;
    server frontend:8080 resolve;
}
upstream member {
    zone member 64k;
    server member:8081 resolve;
}
upstream course {
    zone course 64k;
    server course:8082 resolve;
}
upstream outing {
    zone outing 64k;
    server outing:8083 resolve;
}
