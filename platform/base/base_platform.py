from abc import ABC, abstractmethod
import time

class BasePlatform(ABC):
    @abstractmethod
    def take_off(self)-> None:
        """ 触发起飞 
        
        需要结合 is_hovering 和 wait_until_hovering 判断是否起飞成功，进入悬停状态
        """
        pass    

    @abstractmethod
    def is_hovering(self) -> bool:
        """ 判断悬停状态 
        
        用于判断起飞是否完成
        """
        pass

    def wait_until_hovering(self, timeout: float = 10.0) -> bool:
        """ 阻塞，直到飞行器悬停或超时
        
        Args:
            timeout (float): 超时时间，单位秒，默认为 5 秒

        Returns:
            bool: 是否成功悬停
        """
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.is_hovering():
                print("起飞成功，进入悬停！\n")
                return True
            time.sleep(0.1)
        return False
    
    @abstractmethod
    def land(self)-> bool:
        """ 触发降落 
        
        Returns:
            bool 降落是否成功
        """
        pass

    @abstractmethod
    def get_status(self)-> dict:
        """ 返回 飞行器状态信息 """
        pass

    @abstractmethod
    def stop(self):
        """ 停止飞行
        
        降落，关闭相关线程
        """
        pass

    @abstractmethod
    def emergency_stop(self) -> None:
        """ 紧急停止飞行 
        
        立即切断电机电源，飞行器会直接坠落。
        """
        pass

    # ----- 上下文管理：异常退出是自动清理 ------
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.stop()
        return False