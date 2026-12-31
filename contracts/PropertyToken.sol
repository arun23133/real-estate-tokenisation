// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title PropertyToken — fractional shares in one property (whitelist-only)
/// @notice UNAUDITED, TESTNET / EDUCATIONAL USE ONLY. Not security-audited;
/// must not represent real property or investor funds. Fractional real-estate
/// shares are typically a regulated security — legal advice required before
/// any real issuance. Transfers only between KYC-whitelisted addresses,
/// with per-holder cap, lockup, freeze and pause. No external dependencies.
contract PropertyToken {
    string public name;
    string public symbol;
    uint8 public constant decimals = 0; // whole shares, like the Python model
    uint256 public totalSupply;
    uint256 public immutable maxHoldingBps; // e.g. 2500 = 25% cap
    uint256 public lockupUntil; // unix timestamp; transfers blocked before it (mint exempt)
    string public propertyId;
    address public owner;
    address public pendingOwner;
    address public complianceOfficer;
    bool public paused;

    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    mapping(address => bool) public whitelisted;
    mapping(address => bool) public frozen;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner_, address indexed spender, uint256 value);
    event Whitelisted(address indexed account, bool allowed);
    event Frozen(address indexed account, bool frozen);
    event Paused(bool paused);
    event LockupSet(uint256 lockupUntil);
    event OwnershipTransferred(address indexed from, address indexed to);
    event ForcedTransfer(address indexed from, address indexed to, uint256 value, string reason);

    modifier onlyOwner() { require(msg.sender == owner, "not owner"); _; }
    modifier onlyCompliance() {
        require(msg.sender == owner || msg.sender == complianceOfficer, "not compliance");
        _;
    }
    modifier whenNotPaused() { require(!paused, "paused"); _; }

    constructor(string memory name_, string memory symbol_, string memory propertyId_,
                uint256 totalShares_, uint256 maxHoldingBps_, uint256 lockupUntil_) {
        require(totalShares_ > 0 && maxHoldingBps_ > 0 && maxHoldingBps_ <= 10000, "bad params");
        name = name_; symbol = symbol_; propertyId = propertyId_;
        maxHoldingBps = maxHoldingBps_; lockupUntil = lockupUntil_;
        owner = msg.sender; complianceOfficer = msg.sender;
        totalSupply = totalShares_;
        whitelisted[msg.sender] = true; // treasury
        balanceOf[msg.sender] = totalShares_;
        emit Transfer(address(0), msg.sender, totalShares_);
    }

    /// @notice Pre-flight check returning a reason code (0 = ok) so UIs can
    /// explain a blocked transfer instead of showing a bare revert.
    function canTransfer(address from, address to, uint256 value) public view returns (uint8) {
        if (value == 0) return 7;
        if (paused) return 1;
        if (!whitelisted[from] || !whitelisted[to]) return 2;
        if (frozen[from] || frozen[to]) return 3;
        if (block.timestamp < lockupUntil && from != owner) return 4;
        if (balanceOf[from] < value) return 5;
        if (to != owner && (balanceOf[to] + value) * 10000 > totalSupply * maxHoldingBps) return 6;
        return 0;
    }

    function transfer(address to, uint256 value) external returns (bool) {
        require(canTransfer(msg.sender, to, value) == 0, "transfer not allowed");
        _move(msg.sender, to, value);
        return true;
    }
    function approve(address spender, uint256 value) external returns (bool) {
        require(spender != address(0), "zero address");
        allowance[msg.sender][spender] = value;
        emit Approval(msg.sender, spender, value);
        return true;
    }
    function transferFrom(address from, address to, uint256 value) external returns (bool) {
        uint256 allowed = allowance[from][msg.sender];
        require(allowed >= value, "insufficient allowance");
        require(canTransfer(from, to, value) == 0, "transfer not allowed");
        if (allowed != type(uint256).max) allowance[from][msg.sender] = allowed - value;
        _move(from, to, value);
        return true;
    }

    function setWhitelisted(address account, bool allowed) external onlyCompliance {
        require(account != address(0), "zero address");
        whitelisted[account] = allowed; emit Whitelisted(account, allowed);
    }
    function setWhitelistedBatch(address[] calldata accounts, bool allowed) external onlyCompliance {
        for (uint256 i = 0; i < accounts.length; i++) {
            require(accounts[i] != address(0), "zero address");
            whitelisted[accounts[i]] = allowed; emit Whitelisted(accounts[i], allowed);
        }
    }
    function setFrozen(address account, bool frozen_) external onlyCompliance {
        frozen[account] = frozen_; emit Frozen(account, frozen_);
    }
    function setPaused(bool paused_) external onlyOwner { paused = paused_; emit Paused(paused_); }
    function setLockupUntil(uint256 ts) external onlyOwner { lockupUntil = ts; emit LockupSet(ts); }
    event ComplianceOfficerUpdated(address indexed officer);
    function setComplianceOfficer(address officer) external onlyOwner {
        require(officer != address(0), "zero address"); complianceOfficer = officer;
        emit ComplianceOfficerUpdated(officer);
    }

    /// @notice Court-order / lost-wallet recovery. Heavily logged on purpose;
    /// a production deployment should gate this behind multisig + timelock.
    function forcedTransfer(address from, address to, uint256 value, string calldata reason)
        external onlyOwner
    {
        require(value > 0, "zero value");
        require(whitelisted[to] && !frozen[to], "recipient not whitelisted or frozen");
        require(balanceOf[from] >= value, "insufficient balance");
        _move(from, to, value);
        emit ForcedTransfer(from, to, value, reason);
    }

    function transferOwnership(address newOwner) external onlyOwner {
        require(newOwner != address(0), "zero address"); pendingOwner = newOwner;
    }
    function acceptOwnership() external {
        require(msg.sender == pendingOwner, "not pending owner");
        emit OwnershipTransferred(owner, pendingOwner);
        owner = pendingOwner; pendingOwner = address(0);
        whitelisted[owner] = true; emit Whitelisted(owner, true);
    }
    function _move(address from, address to, uint256 value) internal {
        require(to != address(0), "zero address");
        balanceOf[from] -= value; balanceOf[to] += value;
        emit Transfer(from, to, value);
    }
}
