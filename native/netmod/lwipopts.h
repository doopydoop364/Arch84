/* lwIP for the calculator: IPv4, TCP, UDP, DNS and ping through one wire without addresses of its own. One thread, no sockets of lwIP's: Python has its own (A84..) */
#define NO_SYS 1
#define LWIP_SOCKET 0
#define LWIP_NETCONN 0
#define LWIP_IPV4 1
#define LWIP_IPV6 0             /* the firewall would need the same rules again */
#define LWIP_ARP 0
#define LWIP_ETHERNET 0
#define LWIP_ICMP 1
#define LWIP_RAW 1              /* ping */
#define LWIP_UDP 1
#define LWIP_TCP 1
#define LWIP_DNS 1
#define LWIP_NETIF_LOOPBACK 1   /* to our own address: comes back without going out */
#define IP_REASSEMBLY 0
#define IP_FRAG 0
#define LWIP_STATS 0
#define LWIP_DHCP 0
#define LWIP_IGMP 0
#define TCP_MSS 1160
#define TCP_WND (4 * TCP_MSS)
#define TCP_SND_BUF (2 * TCP_MSS)
#define TCP_SND_QUEUELEN 8
#define MEMP_NUM_TCP_SEG 16
#define MEMP_NUM_TCP_PCB 4
#define MEMP_NUM_TCP_PCB_LISTEN 1
#define MEMP_NUM_UDP_PCB 3
#define MEMP_NUM_RAW_PCB 1
#define TCP_QUEUE_OOSEQ 0       /* the cable keeps the order, and pieces that wait would take the few buffers */
#define DNS_TABLE_SIZE 2
#define DNS_MAX_NAME_LENGTH 128
#define DNS_MAX_SERVERS 1
#define MEM_SIZE 10000
#define MEM_ALIGNMENT 4
#define PBUF_POOL_SIZE 6
#define PBUF_POOL_BUFSIZE 1240
#define SYS_LIGHTWEIGHT_PROT 0
#define LWIP_NOASSERT 1
