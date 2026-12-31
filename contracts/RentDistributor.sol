// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

interface IPropertyToken {
    function balanceOf(address account) external view returns (uint256);
    function totalSupply() external view returns (uint256);
}
interface IERC20Minimal {
    function transfer(address to, uint256 value) external returns (bool);
    function transferFrom(address from, address to, uint256 value) external returns (bool);
    function balanceOf(address account) external view returns (uint256);
}

/// @title RentDistributor — epoch-based pro-rata rent payouts
/// @notice UNAUDITED, TESTNET / EDUCATIONAL USE ONLY. Not security-audited;
/// must not custody real rent or investor funds. The owner funds an epoch
/// (net rent after expenses/withholding, computed off-chain — see the Python
/// `rent.py` for that maths); shareholders claim pro-rata before a deadline;
/// unclaimed funds are reclaimable after it.
/// @dev Known limitation, documented deliberately: claims use balance at
/// claim time against the epoch's supply snapshot, so shares traded mid-epoch
/// can shift entitlement. Production needs balance snapshots or merkle claims.
contract RentDistributor {
    IPropertyToken public immutable propertyToken;
    IERC20Minimal public immutable payoutToken;
    address public owner;
    address public pendingOwner;
    bool public paused;
    uint256 private _reentrancyLock = 1;

    struct Epoch {
        uint256 totalAmount; uint256 supplySnapshot; uint256 claimDeadline;
        uint256 claimedTotal; bool exists; bool reclaimed;
    }
    mapping(uint256 => Epoch) public epochs;
    mapping(uint256 => mapping(address => bool)) public hasClaimed;
    uint256 public nextEpochId = 1;

    event EpochCreated(uint256 indexed epochId, uint256 totalAmount, uint256 claimDeadline);
    event Claimed(uint256 indexed epochId, address indexed holder, uint256 amount);
    event Reclaimed(uint256 indexed epochId, uint256 amount);
    event Paused(bool paused);
    event OwnershipTransferred(address indexed from, address indexed to);

    modifier onlyOwner() { require(msg.sender == owner, "not owner"); _; }
    modifier whenNotPaused() { require(!paused, "paused"); _; }
    modifier nonReentrant() {
        require(_reentrancyLock == 1, "reentrant call");
        _reentrancyLock = 2; _; _reentrancyLock = 1;
    }
    constructor(address propertyToken_, address payoutToken_) {
        require(propertyToken_ != address(0) && payoutToken_ != address(0), "zero address");
        propertyToken = IPropertyToken(propertyToken_);
        payoutToken = IERC20Minimal(payoutToken_);
        owner = msg.sender;
    }

    /// @notice Fund a new rent epoch. Owner must approve payout tokens first.
    function createEpoch(uint256 totalAmount, uint256 claimWindowSeconds)
        external onlyOwner whenNotPaused nonReentrant returns (uint256 epochId)
    {
        require(totalAmount > 0 && claimWindowSeconds > 0, "bad params");
        require(propertyToken.totalSupply() > 0, "no shares issued");
        // Fee-on-transfer payout tokens would underfund the epoch.
        uint256 balBefore = payoutToken.balanceOf(address(this));
        require(payoutToken.transferFrom(msg.sender, address(this), totalAmount), "funding failed");
        require(payoutToken.balanceOf(address(this)) - balBefore == totalAmount, "funding shortfall");
        epochId = nextEpochId++;
        epochs[epochId] = Epoch(totalAmount, propertyToken.totalSupply(),
                                block.timestamp + claimWindowSeconds, 0, true, false);
        emit EpochCreated(epochId, totalAmount, block.timestamp + claimWindowSeconds);
    }

    function claimable(uint256 epochId, address holder) public view returns (uint256) {
        Epoch storage e = epochs[epochId];
        if (!e.exists || e.reclaimed || hasClaimed[epochId][holder]) return 0;
        if (block.timestamp > e.claimDeadline || e.supplySnapshot == 0) return 0;
        return (e.totalAmount * propertyToken.balanceOf(holder)) / e.supplySnapshot;
    }

    function claim(uint256 epochId) external whenNotPaused nonReentrant returns (uint256 amount) {
        amount = claimable(epochId, msg.sender);
        require(amount > 0, "nothing to claim");
        hasClaimed[epochId][msg.sender] = true;
        epochs[epochId].claimedTotal += amount;
        require(payoutToken.transfer(msg.sender, amount), "payout failed");
        emit Claimed(epochId, msg.sender, amount);
    }

    /// @notice After the deadline, return unclaimed rent to the owner.
    function reclaimUnclaimed(uint256 epochId) external onlyOwner nonReentrant returns (uint256 amount) {
        Epoch storage e = epochs[epochId];
        require(e.exists && !e.reclaimed, "bad epoch");
        require(block.timestamp > e.claimDeadline, "claim window open");
        amount = e.totalAmount - e.claimedTotal;
        e.reclaimed = true;
        if (amount > 0) require(payoutToken.transfer(owner, amount), "reclaim failed");
        emit Reclaimed(epochId, amount);
    }

    function setPaused(bool paused_) external onlyOwner { paused = paused_; emit Paused(paused_); }
    function transferOwnership(address newOwner) external onlyOwner {
        require(newOwner != address(0), "zero address"); pendingOwner = newOwner;
    }
    function acceptOwnership() external {
        require(msg.sender == pendingOwner, "not pending owner");
        emit OwnershipTransferred(owner, pendingOwner);
        owner = pendingOwner; pendingOwner = address(0);
    }
}
