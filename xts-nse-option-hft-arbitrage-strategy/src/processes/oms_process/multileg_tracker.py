"""Multi-leg Tracker - Single responsibility: Track multi-leg orders."""

from typing import Dict, Optional, List
from .multileg_order import MultilegOrder, LegOrder, MultilegStatus


class MultilegTracker:
    """Tracks multi-leg orders in memory."""

    def __init__(self, logger=None):
        self.logger = logger
        self._multilegs: Dict[str, MultilegOrder] = {}
        self._leg_to_multileg: Dict[str, str] = {}  # leg_id -> multileg_id

    def add(self, multileg: MultilegOrder) -> None:
        """Add multi-leg order to tracker."""
        self._multilegs[multileg.multileg_id] = multileg

        # Index legs for quick lookup
        for leg in multileg.legs:
            self._leg_to_multileg[leg.leg_id] = multileg.multileg_id

        if self.logger:
            self.logger.info(
                f"Tracking multileg {multileg.multileg_id} with {multileg.num_legs} legs"
            )

    def get(self, multileg_id: str) -> Optional[MultilegOrder]:
        """Get multi-leg order by ID."""
        return self._multilegs.get(multileg_id)

    def get_by_leg_id(self, leg_id: str) -> Optional[MultilegOrder]:
        """Get multi-leg order by leg ID."""
        multileg_id = self._leg_to_multileg.get(leg_id)
        if multileg_id:
            return self._multilegs.get(multileg_id)
        return None

    def update_leg(
        self,
        leg_id: str,
        status: str,
        filled_quantity: int = 0,
        filled_price: float = 0.0,
        exchange_order_id: str = "",
        rejection_reason: str = ""
    ) -> Optional[MultilegOrder]:
        """Update leg status and return updated multileg."""
        multileg = self.get_by_leg_id(leg_id)
        if multileg:
            multileg.update_leg_status(
                leg_id=leg_id,
                status=status,
                filled_quantity=filled_quantity,
                filled_price=filled_price,
                exchange_order_id=exchange_order_id,
                rejection_reason=rejection_reason
            )

            if self.logger:
                leg = multileg.get_leg_by_id(leg_id)
                self.logger.info(
                    f"Leg {leg_id} -> {status} | "
                    f"Multileg {multileg.multileg_id} -> {multileg.status.value}"
                )

            return multileg
        return None

    def update_status(
        self,
        multileg_id: str,
        status: MultilegStatus,
        rejection_reason: str = ""
    ) -> Optional[MultilegOrder]:
        """Update multi-leg status directly."""
        multileg = self.get(multileg_id)
        if multileg:
            multileg.status = status
            multileg.rejection_reason = rejection_reason
            return multileg
        return None

    def remove(self, multileg_id: str) -> Optional[MultilegOrder]:
        """Remove multi-leg order from tracker."""
        multileg = self._multilegs.pop(multileg_id, None)
        if multileg:
            for leg in multileg.legs:
                self._leg_to_multileg.pop(leg.leg_id, None)
        return multileg

    def get_all(self) -> Dict[str, MultilegOrder]:
        """Get all multi-leg orders."""
        return self._multilegs.copy()

    def get_pending(self) -> List[MultilegOrder]:
        """Get all non-terminal multi-leg orders."""
        return [
            ml for ml in self._multilegs.values()
            if not ml.is_complete()
        ]

    def get_by_status(self, status: MultilegStatus) -> List[MultilegOrder]:
        """Get multi-leg orders by status."""
        return [
            ml for ml in self._multilegs.values()
            if ml.status == status
        ]

    def count(self) -> int:
        """Get total count of tracked multilegs."""
        return len(self._multilegs)

    def get_stats(self) -> Dict:
        """Get tracker statistics."""
        stats = {
            "total": len(self._multilegs),
            "by_status": {},
        }

        for status in MultilegStatus:
            count = len([ml for ml in self._multilegs.values() if ml.status == status])
            if count > 0:
                stats["by_status"][status.value] = count

        return stats
