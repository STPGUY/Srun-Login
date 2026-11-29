from hashlib import sha1
from json import loads, dumps, load
from random import choice
from re import compile
from sys import stdout
from time import time, sleep, localtime
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter

from apscheduler.schedulers.blocking import BlockingScheduler
from loguru import logger
from requests import Session

from utils.base import b64encode
from utils.device import devices
from utils.hash import md5
from utils.xencode import xencode

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 "
    " Safari/537.36 Edg/128.0.0.0"
}
auths = []
scheduler = None
high_freq_job_id = None
last_check_log_time = 0
_cached_host: str | None = None

KICK_OFF_HOUR = 1
KICK_OFF_MINUTE = 30
BURST_START_MINUTE = 29
BURST_END_MINUTE = 36
WATCH_END_MINUTE = 45
BURST_INTERVAL_SECONDS = 10
WATCH_INTERVAL_SECONDS = 60
LOW_FREQ_INTERVAL_MINUTES = 15


class Manager(Session):
    def __init__(self, username: str = "", password: str = ""):
        super().__init__()
        self.acid: int = 0
        self.max_ac_id: int = 10
        self.n: str = "200"
        self.vtype: str = "1"
        self.enc_ver: str = "srun_bx1"
        self.username = username
        self.password = password
        self.logger = logger
        adapter = HTTPAdapter(
            max_retries=Retry(
                total=3, backoff_factor=0.5, status_forcelist=[500, 502, 503, 504]
            )
        )
        self.mount("http://", adapter)
        self.mount("https://", adapter)
        self.host = self.get_host()
        self.token, self.checksum, self.info = None, None, None
        self.ip = None

    def get_host(self):
        global _cached_host
        if _cached_host:
            return _cached_host
        hosts = [
            "http://192.168.112.30",
            "https://login.hdu.edu.cn",
            "https://portal.hdu.edu.cn",
        ]
        for i in hosts:
            try:
                self.get(i, timeout=5)
                _cached_host = i
                return i
            except Exception as e:
                self.logger.info(f"Host {i} {e}")
        self.logger.error("Failed to get host...")
        exit(-1)

    def get_ip(self, force: bool = False, retries: int = 3) -> str:
        if self.ip and not force:
            return self.ip
        for attempt in range(retries):
            try:
                resp = self.get(
                    self.host + "/srun_portal_pc", headers=headers, timeout=5
                ).text
                self.ip = (
                    compile(
                        r"((1\d{2}|25[0-5]|2[0-4]\d|[1-9]?\d)\.){3}(25[0-5]|2[0-4]\d|1\d{2}|[1-9]?\d)"
                    )
                    .search(resp)
                    .group()
                )
                return self.ip
            except AttributeError:
                self.logger.error(f"Failed to get IP (attempt {attempt + 1}/{retries})")
                sleep(2)
        self.logger.error("All IP retrieval attempts failed")
        exit(-1)

    def get_token(self, ip: str) -> str:
        callback = f"jQuery1124015280105355320628_{round(time() * 1000)}"
        params = {
            "callback": callback,
            "username": self.username,
            "ip": ip,
            "_": round(time() * 1000),
        }
        resp = self.get(
            self.host + "/cgi-bin/get_challenge",
            headers=headers,
            params=params,
            timeout=10,
        ).text.strip(callback + "()")
        self.logger.debug(resp)
        token = loads(resp)["challenge"]
        self.logger.info(f"Token: {token}")
        return token

    def get_info(self, ip: str) -> str:
        return "{SRBX1}" + b64encode(
            xencode(
                dumps(
                    {
                        "username": self.username,
                        "password": self.password,
                        "ip": ip,
                        "acid": str(self.acid),
                        "enc_ver": self.enc_ver,
                    }
                ),
                self.token,
            )
        )

    def get_checksum(self, ip: str) -> str:
        checksum = self.token + self.username
        checksum += self.token + md5(self.password, self.token)
        checksum += self.token + str(self.acid)
        checksum += self.token + ip
        checksum += self.token + self.n
        checksum += self.token + self.vtype
        checksum += self.token + self.info
        return sha1(checksum.encode()).hexdigest()

    def login(self) -> dict:
        while True:
            ip = self.get_ip()
            self.token = self.get_token(ip)
            self.info = self.get_info(ip)
            self.checksum = self.get_checksum(ip)
            callback = f"jQuery1124015280105355320628_{round(time() * 1000)}"
            device = choice(devices)
            params = {
                "callback": callback,
                "action": "login",
                "username": self.username,
                "password": "{MD5}" + md5(self.password, self.token),
                "os": device[0],
                "name": device[1],
                "double_stack": "0",
                "chksum": self.checksum,
                "info": self.info,
                "ac_id": str(self.acid),
                "ip": ip,
                "n": self.n,
                "type": self.vtype,
                "_": round(time() * 1000),
            }
            resp = self.get(
                self.host + "/cgi-bin/srun_portal",
                headers=headers,
                params=params,
                timeout=10,
            ).text
            result: dict = loads(resp.strip(callback + "()"))
            self.logger.debug(result)
            if result.get("suc_msg"):
                self.logger.success(
                    f"login: {result['suc_msg']} {self.username} {result.get('online_ip')}"
                )
                return result
            self.logger.error(f"{result.get('error')}: {result.get('error_msg')}")
            if "BAS" in result.get("error_msg") or "Nas" in result.get("error_msg"):
                self.logger.error("ac_id error, retry in 5 seconds...")
                self.acid += 1
                if self.acid > self.max_ac_id:
                    self.logger.error(
                        f"ac_id exceeded maximum limit of {self.max_ac_id}, giving up"
                    )
                    result["error_msg"] = "4xx"
                    return result
                sleep(5)
                continue
            elif "E2901" in result.get("error_msg"):
                self.logger.error("username or password error...")
                result["error_msg"] = "4xx"
                return result
            elif "E2606" in result.get("error_msg"):
                self.logger.error("user is disabled...")
                result["error_msg"] = "4xx"
                return result
            return result

    def logout(self) -> dict:
        callback = f"jQuery112405185119642573086_{round(time() * 1000)}"
        t = round(time())
        status = self.check()
        username = status.get("user_name") if status.get("user_name") else self.username
        ip = status.get("online_ip") if status.get("online_ip") else self.get_ip()
        params = {
            "callback": callback,
            "username": username,
            "ip": ip,
            "time": t,
            "unbind": "1",
            "sign": sha1(f"{t}{username}{ip}1{t}".encode()).hexdigest(),
            "_": round(time() * 1000),
        }
        resp = self.get(
            self.host + "/cgi-bin/rad_user_dm",
            headers=headers,
            params=params,
            timeout=10,
        ).text
        result: dict = loads(resp.strip(callback + "()"))
        self.logger.debug(result)
        self.logger.info(f"logout: {result.get('error')}")
        return result

    def check(self) -> dict:
        global last_check_log_time
        callback = f"jQuery112405185119642573086_{round(time() * 1000)}"
        params = {"callback": callback, "_": round(time() * 1000)}
        resp = self.get(
            self.host + "/cgi-bin/rad_user_info",
            headers=headers,
            params=params,
            timeout=10,
        ).text
        result: dict = loads(resp.strip(callback + "()"))
        self.logger.debug(result)
        current_time = time()
        if current_time - last_check_log_time >= 1800:  # 30 minutes = 1800 seconds
            self.logger.info(f"check: {result.get('error')}")
            last_check_log_time = current_time
        return result


def network_check(manager: Manager = None, auths: list = None):
    if manager is None:
        logger.error("Manager instance is required")
        return
    if auths is None:
        logger.error("Auth list is required")
        return

    logger.debug("Check status...")
    status = manager.check()
    if status.get("error") != "ok":
        logger.warning(f"{status.get('error')}, try to login...")
        manager.ip = None
        failed = True
        while failed:
            auth = choice(auths)
            manager.username, manager.password = auth["username"], auth["password"]
            failed = manager.login().get("error_msg") == "4xx"
            if failed:
                logger.debug(
                    "username or password is incorrect, retry in 2 seconds..."
                )
                sleep(2)
        logger.success("Network connection restored")
        stop_high_frequency_check()
    else:
        stop_high_frequency_check()


def validate_auths(auths):
    if not isinstance(auths, list):
        return False
    for auth in auths:
        if (
            not isinstance(auth, dict)
            or "username" not in auth
            or "password" not in auth
        ):
            return False
        if not auth["username"] or not auth["password"]:
            return False
    return True


def start_high_frequency_check(manager, auths_list, interval_seconds):
    """启动高频检测任务；间隔由调用方传入，支持 01:29-01:36 的 10 秒轮询和 01:36-01:45 的 60 秒轮询"""
    global scheduler, high_freq_job_id
    logger.info(f"Starting network check (every {interval_seconds}s)")
    job = scheduler.add_job(
        network_check,
        "interval",
        seconds=interval_seconds,
        args=[manager, auths_list],
        id="high_freq_check",
        replace_existing=True,
    )
    high_freq_job_id = job.id
    if interval_seconds == BURST_INTERVAL_SECONDS:
        network_check(manager, auths_list)


def stop_high_frequency_check():
    """停止高频检测任务"""
    global scheduler, high_freq_job_id
    if high_freq_job_id and scheduler.get_job(high_freq_job_id):
        scheduler.remove_job(high_freq_job_id)
        logger.info("Stopped high frequency network check")
        high_freq_job_id = None


def quarterly_check(manager: Manager = None, auths: list = None):
    """低峰期定时巡检；高峰窗口 01:29-01:45 内跳过，避免与高频检查冲突"""
    now = localtime()
    if (
        now.tm_hour == KICK_OFF_HOUR
        and BURST_START_MINUTE <= now.tm_min <= WATCH_END_MINUTE
    ):
        logger.debug("Skip low frequency check during burst window")
        return
    network_check(manager, auths)


def main():
    global auths
    logger.remove()
    logger.add(
        "srun_login.log",
        rotation="10 MB",
        retention="30 days",
        level="DEBUG",
        format="<g>{time:MM-DD HH:mm:ss}</g> [<lvl>{level}</lvl>] <c><u>srun_login</u></c> | {message}",
    )
    logger.add(
        stdout,
        level="INFO",
        format="<g>{time:MM-DD HH:mm:ss}</g> [<lvl>{level}</lvl>] <c><u>srun_login</u></c> | {message}",
    )
    try:
        auths = load(open("auth.json", "r", encoding="utf-8"))
        if not validate_auths(auths):
            logger.bind(module="srun_login").error(
                "Invalid auth.json format, please check"
            )
            exit(-1)
    except Exception as e:
        logger.bind(module="srun_login").error(f"{e}, please check auth.json")
        exit(-1)

    manager = Manager()
    logger.info("Initial network check...")
    network_check(manager, auths)

    global scheduler
    scheduler = BlockingScheduler()

    scheduler.add_job(
        start_high_frequency_check,
        "cron",
        hour=KICK_OFF_HOUR,
        minute=BURST_START_MINUTE,
        second=0,
        args=[manager, auths, BURST_INTERVAL_SECONDS],
        misfire_grace_time=3600,
        coalesce=True,
    )

    scheduler.add_job(
        start_high_frequency_check,
        "cron",
        hour=KICK_OFF_HOUR,
        minute=BURST_END_MINUTE,
        second=0,
        args=[manager, auths, WATCH_INTERVAL_SECONDS],
        misfire_grace_time=3600,
        coalesce=True,
    )

    scheduler.add_job(
        stop_high_frequency_check,
        "cron",
        hour=KICK_OFF_HOUR,
        minute=WATCH_END_MINUTE,
        second=0,
        misfire_grace_time=3600,
        coalesce=True,
    )

    scheduler.add_job(
        quarterly_check,
        "cron",
        minute=f"*/{LOW_FREQ_INTERVAL_MINUTES}",
        args=[manager, auths],
        misfire_grace_time=3600,
        coalesce=True,
    )

    logger.info("Process started")
    scheduler.start()


if __name__ == "__main__":
    main()
